"""Prepare shared requests for delivered methods; never run scientific code here."""
import json
import re
import shutil
import time
import uuid
import zipfile
from pathlib import Path
from pydantic import BaseModel, ConfigDict, Field

from biopack.common import ROOT, require, read_json, write_json, sha256
from biopack.advisor.vector_index import digest
from biopack.interfaces.registry import interface_scope
from biopack.interfaces.snapshot import snapshot,delivered_snapshot,check_validation_compatibility
from biopack.validation import validate_inputs
from biopack.web import library


class Preparation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    request_id:str=Field(min_length=8,max_length=120,pattern=r'^[A-Za-z0-9_.:-]+$')
    title:str=Field(default='Method comparison',min_length=1,max_length=150)
    entry_ids:list[str]=Field(min_length=2,max_length=30)
    request_ids:list[str]=Field(min_length=1,max_length=8)
    data_ids:list[str]=Field(default_factory=list,max_length=30)


class Benchmarks:
    def __init__(self,store,stage):
        self.store=store;self.stage=stage
        with store.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS benchmark_preparations (id TEXT PRIMARY KEY, request_id TEXT UNIQUE, payload_sha256 TEXT, created REAL)')
            columns={r[1] for r in db.execute('PRAGMA table_info(benchmark_preparations)')}
            if 'receipt_sha256' not in columns:db.execute('ALTER TABLE benchmark_preparations ADD COLUMN receipt_sha256 TEXT')

    def save(self,folder,value):
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            temporary=folder/(uuid.uuid4().hex+'.json.tmp');write_json(temporary,value)
            temporary.replace(folder/'preparation.json')
            db.execute('UPDATE benchmark_preparations SET receipt_sha256=? WHERE id=?',(sha256(folder/'preparation.json'),value['id']))

    def folder(self,key):
        require(bool(re.fullmatch('[0-9a-f]{32}',key)),'E_PATH','Invalid preparation ID')
        return self.store.root/'benchmarks'/key

    def get(self,key):
        folder=self.folder(key)
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM benchmark_preparations WHERE id=?',(key,)).fetchone()
            require(row is not None,'E_BENCHMARK','Unknown benchmark preparation')
            if (folder/'preparation.json').is_file():
                require(not row['receipt_sha256'] or sha256(folder/'preparation.json')==row['receipt_sha256'],'E_CHECKSUM','Preparation receipt changed')
                return read_json(folder/'preparation.json')
        return {'id':key,'status':'preparing','notice':'An existing preparation is pending or interrupted; reconnect does not repeat it.'}

    def list(self):
        with self.store.connect() as db:rows=db.execute('SELECT id FROM benchmark_preparations ORDER BY created DESC LIMIT 100').fetchall()
        return [self.get(row['id']) for row in rows]

    def prepare(self,payload):
        require(len(set(payload.entry_ids))==len(payload.entry_ids),'E_BENCHMARK','Choose distinct method deliveries')
        require(all(re.fullmatch('[0-9a-f]{24}',x) for x in payload.entry_ids),'E_BENCHMARK','Invalid delivery ID')
        require(len(set(payload.request_ids+payload.data_ids))==len(payload.request_ids+payload.data_ids),'E_INPUT','Duplicate input upload references')
        fingerprint=digest(payload.model_dump());key=uuid.uuid4().hex
        with self.store.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            prior=db.execute('SELECT * FROM benchmark_preparations WHERE request_id=?',(payload.request_id,)).fetchone()
            if prior:
                require(prior['payload_sha256']==fingerprint,'E_DUPLICATE_REQUEST','Request ID is already associated with different preparation inputs')
            else:db.execute('INSERT INTO benchmark_preparations (id,request_id,payload_sha256,created) VALUES (?,?,?,?)',(key,payload.request_id,fingerprint,time.time()))
        if prior:return self.get(prior['id'])
        folder=self.folder(key);folder.mkdir(parents=True)
        result={'id':key,'title':payload.title,'status':'preparing','created':time.time(),
                'scientific_execution':'not_run','rows':[],'request_id':payload.request_id}
        self.save(folder,result)
        try:
            bundles=[];public=[];signature=None;definition=None
            for entry_id in payload.entry_ids:
                entry=library.select(self.store,entry=entry_id)
                require(entry is not None,'E_METHOD_UNAVAILABLE','Selected delivery is unavailable')
                path=Path(entry['_bundle_path']);bundle=read_json(path)
                with interface_scope(bundle.get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})):
                    active=snapshot(bundle['contract_id'])
                spec=delivered_snapshot(path);check_validation_compatibility(spec,active);current=digest(spec)
                if signature is None:signature=current;definition=spec
                require(bundle['contract_id']==definition['contract_id'] and current==signature,
                        'E_BENCHMARK_INTERFACE','All methods must share an identical interface ID, schemas and scientific rules; a common format or label is not enough')
                require(all(spec['validators'].get(k) for k in ['input','output']),'E_BENCHMARK_INTERFACE','Input and output validators are required')
                launcher=path.parent/'run.py'
                public.append({'entry_id':entry_id,'tool_id':entry['tool_id'],'version':entry['version'],
                    'contract_id':bundle['contract_id'],'image_id':bundle['image_id'],'bundle_sha256':sha256(path),
                    'launcher_sha256':sha256(launcher) if launcher.is_file() else None,
                    'frozen_definition_sha256':current,'active_definition_sha256':digest(active),
                    'has_sif':entry['has_sif'],'validation':bundle.get('validation',{}),
                    'source':bundle['tool'].get('source',{}),'software_inventory':bundle.get('software_inventory',{})})
                bundles.append(bundle)
            with interface_scope(bundles[0].get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})):
                staged=self.stage(payload,folder/'inputs')
            paths=[Path(p) for values in staged.values() for p in values]
            require(set(staged)=={definition['contract_id']},'E_BENCHMARK_INTERFACE','Every request must use the common method interface')
            request_records=[]
            for path in paths:
                require(path.is_relative_to(folder),'E_PATH','Request staging escaped the preparation directory')
                request=read_json(path);checksum=sha256(path)
                for method,bundle in zip(public,bundles):
                    with interface_scope(bundle.get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]})):
                        validate_inputs(request,path.parent)
                    result['rows'].append({'entry_id':method['entry_id'],'request':path.relative_to(folder).as_posix(),
                        'request_sha256':checksum,'input_check':'passed','analysis':'not_run','output_check':'not_run'})
                request_records.append({'path':path.relative_to(folder).as_posix(),'sha256':checksum})
            write_json(folder/'input-output-specification.json',definition)
            write_json(folder/'packaging-interface.json',{**bundles[0].get('interface_configuration',{'version':'1.0.0','mode':'defaults','contracts':[]}),
                                                        'preferred_contracts':[definition['contract_id']]})
            shutil.copyfile(ROOT/'biopack/benchmark_runner.py',folder/'run-benchmark.py')
            (folder/'README.md').write_text('''# Prepared method comparison

All selected deliveries were checked against one frozen input/output definition
and byte-identical requests. This is input preflight, not a benchmark result.
No methods, images, accuracy metrics or scientific results are generated here.

1. Obtain each full delivery (bundle.json, run.py, images, assets). They are not
   duplicated into this preparation package. Bundle and launcher hashes are fixed.
2. Inspect input-output-specification.json and preparation.json. Verify the input
   declarations, biological design, method prerequisites and evaluation metrics.
3. On the target machine, use Python 3.11+ and the desired container runtime:

```bash
python3 run-benchmark.py --runtime docker --output /results/comparison-01 \\
  --bundle FIRST_ENTRY_ID=/deliveries/first/bundle.json \\
  --bundle SECOND_ENTRY_ID=/deliveries/second/bundle.json
```

Use `--runtime singularity` or `--runtime apptainer` only for deliveries with SIF.
The output directory must be new. Each method receives the same request file and
inputs; only the external delivery selection and output directory change.
The launcher writes an outcome ledger including failed attempts. Container result
validation and independent original-method fidelity are separate. No accuracy or
speed ranking is implied. Missing dependencies/assets are not auto-replaced.

Slurm: allocate resources meeting every request, then run the same command in a
site submission script. This export is not evidence of an actual HPC execution.
''',encoding='utf-8')
            files={p.relative_to(folder).as_posix():sha256(p) for p in folder.rglob('*') if p.is_file() and p.name!='preparation.json'}
            result.update(status='passed',methods=public,requests=request_records,files=files,
                          contract_id=definition['contract_id'],interface_sha256=signature,
                          scope='Same-request input preparation only. All analysis and output/fidelity checks remain not_run.')
            self.save(folder,result)
            return result
        except Exception as exc:
            result.update(status='failed',error={'code':getattr(exc,'code','E_BENCHMARK_PREPARATION'),'message':str(getattr(exc,'detail',exc))})
            self.save(folder,result)
            raise

    def export(self,key):
        result=self.get(key);require(result['status']=='passed','E_BENCHMARK','Preparation has not passed')
        folder=self.folder(key)
        for name,checksum in result['files'].items():
            path=(folder/name).resolve()
            require(path.is_relative_to(folder.resolve()) and path.is_file() and sha256(path)==checksum,'E_CHECKSUM','Prepared inputs or definition changed')
        archive=folder/'benchmark-preparation.zip'
        if not archive.is_file():
            stage=folder/(uuid.uuid4().hex+'.zip')
            with zipfile.ZipFile(stage,'w',zipfile.ZIP_DEFLATED) as z:
                for name in sorted([*result['files'],'preparation.json']):z.write(folder/name,name)
            stage.replace(archive)
        with zipfile.ZipFile(archive) as z:
            require(set(z.namelist())==set(result['files'])|{'preparation.json'},'E_CHECKSUM','Unexpected benchmark archive contents')
            import hashlib
            for name,checksum in {**result['files'],'preparation.json':sha256(folder/'preparation.json')}.items():
                require(hashlib.sha256(z.read(name)).hexdigest()==checksum,'E_CHECKSUM','Benchmark archive changed')
        return archive
