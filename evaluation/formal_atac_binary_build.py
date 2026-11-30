"""Reuse native Signac/SnapATAC2 workflows for a distinct binary-input mode."""
import json
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    study=Path('D:/BioPack/formal-study-20261125');dest=study/'atac-binary-build-01';dest.mkdir(exist_ok=False);ctx=dest/'context';ctx.mkdir()
    base_id='sha256:15c4f1d0fd97cb8263dac46e5d0ab1d6f3565baa63a168d551fe442f2e809793';base='biopack/formal-atac-base:20261125';tag='biopack/formal-atac-binary:20261125-a01'
    shutil.copyfile(ROOT/'biopack/atac_binary.py',ctx/'atac_binary.py');shutil.copyfile(ROOT/'data_types/atac_region_presence.schema.json',ctx/'atac_region_presence.schema.json')
    shutil.copytree(ROOT/'task_specs/dimensionality_reduction/atac_binary_embedding',ctx/'atac_binary_embedding')
    records=[]
    for name in ('signac','snapatac2'):
        t=read_json(ROOT/'artifacts/arena-atac-20261125/delivery'/(name+'.bundle.json'))['tool']
        t.update(tool_id=t['tool_id']+'-binary',contract_id='dimensionality_reduction/atac_binary_embedding@1.0.0',adapter_version='0.2.0',origin='developer_authored_upstream_adapter')
        records.append(t)
    write_json(ctx/'registry.json',{'tools':records});write_json(dest/'tools.json',{'tools':records})
    (ctx/'Dockerfile').write_text('FROM '+base+'\nCOPY atac_binary.py /opt/biopack/biopack/atac_binary.py\nCOPY atac_region_presence.schema.json /opt/biopack/data_types/atac_region_presence.schema.json\nCOPY atac_binary_embedding /opt/biopack/task_specs/dimensionality_reduction/atac_binary_embedding\nCOPY registry.json /opt/biopack/tools/registry.json\n')
    write_json(dest/'context-manifest.json',{str(p.relative_to(ctx)):sha256(p) for p in ctx.rglob('*') if p.is_file()})
    row=dict(status='started',base_image_id=base_id,stage='development_build',algorithm_modified=False,native_helpers='byte-identical inherited upstream calls',context_sha256=sha256(dest/'context-manifest.json'),model_calls=0);start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',base_id,base],check=True);cmd=['docker','build','--network','none','--progress','plain','-t',tag,str(ctx)];row['command']=cmd
            with (dest/'build.log').open('w',encoding='utf-8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=300)
            row['returncode']=r.returncode;require(r.returncode==0,'E_BUILD','Inspect build log')
            info=json.loads(process.check_output(['docker','inspect',tag],text=True))[0];row.update(status='passed',image_id=info['Id'],image_size_bytes=info['Size'],image_tag=tag)
    except Exception as exc:row.update(status='failed',error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start;write_json(dest/'receipt.json',row);print(json.dumps(row,indent=2))


if __name__=='__main__':main()
