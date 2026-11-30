"""New development build for a new annotation interface, retaining old images."""
from pathlib import Path
import json
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    root=Path('D:/BioPack/formal-study-20261125');dest=root/'scrna-shared-build-03';dest.mkdir(exist_ok=False)
    prior=read_json(root/'scrna-shared-build-02/receipt.json');context=dest/'context';context.mkdir()
    base='biopack/formal-scrna-interface1:20261125';tag='biopack/formal-scrna-shared:20261125-a03'
    shutil.copyfile(ROOT/'biopack/annotation_v2.py',context/'annotation_v2.py')
    shutil.copytree(ROOT/'task_specs/cell_annotation/reference_transfer_v2',context/'reference_transfer_v2')
    registry=read_json(root/'scrna-shared-build-02/tools.json')
    for t in registry['tools']:
        t['contract_id']='cell_annotation/reference_transfer@2.0.0';t['adapter_version']='0.2.0'
        t['interface_migration']='New version explicitly handles native abstention; scientific adapter/helper unchanged.'
    write_json(context/'registry.json',registry);write_json(dest/'tools.json',registry)
    (context/'Dockerfile').write_text('FROM '+base+'\nCOPY annotation_v2.py /opt/biopack/biopack/annotation_v2.py\nCOPY reference_transfer_v2 /opt/biopack/task_specs/cell_annotation/reference_transfer_v2\nCOPY registry.json /opt/biopack/tools/registry.json\n')
    write_json(dest/'context-manifest.json',{str(p.relative_to(context)):sha256(p) for p in context.rglob('*') if p.is_file()})
    row=dict(status='started',stage='development_build',origin='developer_authored',base_image_id=prior['image_id'],
        reason='Version 1 rejects native empty unassigned labels; preserve failed attempt and use independently tested version 2 definition.',
        algorithm_modified=False,model_calls=0,prior_attempt=str(root/'annotation-analysis-01'),context_sha256=sha256(dest/'context-manifest.json'))
    write_json(dest/'receipt.json',row);start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',prior['image_id'],base],check=True)
            cmd=['docker','build','--network','none','--progress','plain','-t',tag,str(context)];row['command']=cmd
            with (dest/'build.log').open('w',encoding='utf-8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=300)
            row['returncode']=r.returncode;require(r.returncode==0,'E_BUILD','See build log')
            info=json.loads(process.check_output(['docker','inspect',tag],text=True))[0]
            row.update(status='passed',image_id=info['Id'],image_size_bytes=info['Size'],image_tag=tag)
    except Exception as exc:row.update(status='failed',error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start;write_json(dest/'receipt.json',row);print(json.dumps(row,indent=2))


if __name__=='__main__':main()
