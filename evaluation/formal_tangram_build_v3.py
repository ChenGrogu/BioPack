"""Reuse verified Tangram environment; disclose and pin one dense-array API fix."""
import json
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    study=Path('D:/BioPack/formal-study-20261125');dest=study/'tangram-clusters-build-03';dest.mkdir(exist_ok=False);ctx=dest/'context';ctx.mkdir()
    source=read_json(ROOT/'artifacts/tangram-web-e2e/acceptance.json');base_id=source['image_id'];base='biopack/formal-tangram-base:20261125';tag='biopack/formal-tangram:20261125-a03'
    for folder in ('biopack','task_specs','data_types','extensions','taxonomy','interfaces'):
        shutil.copytree(ROOT/folder,ctx/folder,ignore=shutil.ignore_patterns('__pycache__','*.pyc','active.json'))
    write_json(ctx/'interfaces/active.json',{'version':'1.0.0','contracts':[]})
    shutil.copyfile(ROOT/'adapters/tangram_clusters/adapter.py',ctx/'generated_adapter.py')
    patch='''import hashlib, json
from pathlib import Path
import tangram.mapping_utils as m
import numpy as np
from scipy import sparse
p=Path(m.__file__);before=p.read_bytes()
assert hashlib.sha256(before).hexdigest()=="3aaddf186006bdeed336bb013a2bfc152417872c9e1ebd9b7480a7708bdacdd1"
old='elif isinstance(adata_sc.X, np.ndarray):\\n        S = np.array(adata_sc[:, training_genes].X.toarray(), dtype="float32",)'
new='elif isinstance(adata_sc.X, np.ndarray):\\n        S = np.array(adata_sc[:, training_genes].X, dtype="float32", order="C")'
s=before.decode();assert s.count(old)==1;s=s.replace(old,new);p.write_text(s)
x=np.array([[0,2,5],[3,0,7]],dtype=float)
assert np.array_equal(np.array(x,dtype='float32'),np.array(sparse.csr_matrix(x).toarray(),dtype='float32'))
r={'type':'installation_API_compatibility','reason':'NumPy ndarray has no toarray method; canonical C-order makes dense and sparse native tensor allocation physically identical','before_sha256':hashlib.sha256(before).hexdigest(),'after_sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'algorithm_modified':False,'array_conversion_roundtrip':'passed','original_source_saved':'/opt/biopack/tangram_mapping_utils.original.py'}
Path('/opt/biopack/tangram_mapping_utils.original.py').write_bytes(before)
Path('/opt/biopack/tangram_api_repair.json').write_text(json.dumps(r,indent=2))
print(json.dumps(r))
'''
    (ctx/'repair.py').write_text(patch,encoding='utf8')
    t=dict(tool_id='tangram-reference-populations',contract_id='spatial_mapping/reference_populations@1.0.0',adapter='generated_adapter:run',adapter_version='0.1.0',package='biopack',version='1.0.4',
        original_entrypoint='tangram.pp_adatas -> tangram.map_cells_to_space(mode=clusters)',source=source['source'],assets=[],image=None,sif=None,origin='developer_authored_upstream_adapter',
        evidence=[dict(file='tangram/mapping_utils.py',meaning='Documented clusters mode with label aggregation and population-to-location probabilities')],original_package=dict(name='tangram-sc',version='1.0.4',commit='4c68995a418f41dc8caef567598c4d9b47781a13',compatibility_patch='ndarray API fix with C-contiguous tensor allocation; values exact, hashes recorded'),status='adapted_not_validated')
    write_json(ctx/'tools/registry.json',{'tools':[t]});write_json(dest/'tools.json',{'tools':[t]})
    (ctx/'Dockerfile').write_text('FROM '+base+'\nUSER root\nCOPY biopack /opt/biopack/biopack\nCOPY task_specs /opt/biopack/task_specs\nCOPY data_types /opt/biopack/data_types\nCOPY extensions /opt/biopack/extensions\nCOPY taxonomy /opt/biopack/taxonomy\nCOPY interfaces /opt/biopack/interfaces\nCOPY tools /opt/biopack/tools\nCOPY generated_adapter.py repair.py /opt/biopack/\nRUN python /opt/biopack/repair.py\nENV BIOPACK_TOOL=tangram-reference-populations\nUSER 65532:65532\n')
    write_json(dest/'context-manifest.json',{str(p.relative_to(ctx)):sha256(p) for p in ctx.rglob('*') if p.is_file()})
    row=dict(status='started',stage='development_build',source_image_id=base_id,source_reuse=True,model_calls=0,algorithm_modified=False,api_compatibility_repair=True);start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',base_id,base],check=True);cmd=['docker','build','--network','none','--progress','plain','-t',tag,str(ctx)];row['command']=cmd
            with (dest/'build.log').open('w',encoding='utf8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=600)
            row['returncode']=r.returncode;require(r.returncode==0,'E_BUILD','Inspect build log')
            info=json.loads(process.check_output(['docker','inspect',tag],text=True))[0];row.update(status='passed',image_id=info['Id'],image_size_bytes=info['Size'],image_tag=tag)
            repair=json.loads(process.check_output(['docker','run','--rm','--network','none','--entrypoint','cat',info['Id'],'/opt/biopack/tangram_api_repair.json'],text=True));write_json(dest/'api-repair.json',repair)
    except Exception as exc:row.update(status='failed',error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start;write_json(dest/'receipt.json',row);print(json.dumps(row,indent=2))


if __name__=='__main__':main()
