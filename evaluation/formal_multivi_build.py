"""Install fixed MultiVI adapter into a measured reusable CPU environment."""
from pathlib import Path
import json
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    study=Path('D:/BioPack/formal-study-20261125');dest=study/'multivi-adapter-build-01';dest.mkdir(exist_ok=False);ctx=dest/'context';ctx.mkdir()
    env=read_json(study/'multivi-environment-build-02/receipt.json');require(env['status']=='passed','E_BUILD','Missing CPU environment')
    for folder in ('biopack','task_specs','data_types','extensions','taxonomy','interfaces'):
        shutil.copytree(ROOT/folder,ctx/folder,ignore=shutil.ignore_patterns('__pycache__','*.pyc','active.json'))
    write_json(ctx/'interfaces/active.json',{'version':'1.0.0','contracts':[]})
    shutil.copyfile(ROOT/'adapters/multivi/adapter.py',ctx/'generated_adapter.py')
    distribution=next(x for x in read_json(study/'multivi-environment-build-02/scvi-tools-pypi-1.4.2.json')['urls'] if x['packagetype']=='sdist')
    t=dict(tool_id='multivi-paired-presence',contract_id='multimodal_integration/paired_rna_atac_presence@1.0.0',adapter='generated_adapter:run',adapter_version='0.1.0',package='biopack',version='1.4.2',original_entrypoint='scvi.model.MULTIVI.setup_mudata -> MULTIVI.train -> get_latent_representation',source={'source_ids':['scvi-tools-1.4.2'],'snapshots':[dict(source_id='scvi-tools-1.4.2',original=distribution['url'],snapshot_sha256=distribution['digests']['sha256'])]},assets=[],image=None,sif=None,origin='developer_authored_upstream_adapter',evidence=[dict(file='src/scvi/model/_multivi.py',meaning='Native joint RNA/ATAC model training and posterior latent means')],original_package=dict(name='scvi-tools',version='1.4.2'),status='adapted_not_validated')
    write_json(ctx/'tools/registry.json',{'tools':[t]});write_json(dest/'tools.json',{'tools':[t]})
    (ctx/'Dockerfile').write_text('FROM '+env['image_tag']+'\n'+''.join('COPY '+f+' /opt/biopack/'+f+'\n' for f in ('biopack','task_specs','data_types','extensions','taxonomy','interfaces','tools'))+'COPY generated_adapter.py /opt/biopack/generated_adapter.py\nENV BIOPACK_TOOL=multivi-paired-presence\n')
    write_json(dest/'context-manifest.json',{str(p.relative_to(ctx)):sha256(p) for p in ctx.rglob('*') if p.is_file()});tag='biopack/formal-multivi:20261125-a01';row=dict(status='started',source_image_id=env['image_id'],algorithm_modified=False,model_calls=0,source_reuse=True);start=time.monotonic()
    try:
        with process.runtime_session():
            cmd=['docker','build','--network','none','--progress','plain','-t',tag,str(ctx)];row['command']=cmd
            with (dest/'build.log').open('w',encoding='utf8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=300)
            row['returncode']=r.returncode;require(r.returncode==0,'E_BUILD','Inspect log')
            info=json.loads(process.check_output(['docker','inspect',tag],text=True))[0];row.update(status='passed',image_id=info['Id'],image_size_bytes=info['Size'],image_tag=tag)
    except Exception as exc:row.update(status='failed',error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start;write_json(dest/'receipt.json',row);print(json.dumps(row,indent=2))


if __name__=='__main__':main()
