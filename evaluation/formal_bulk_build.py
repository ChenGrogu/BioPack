"""Developer-authored shared PyDESeq2/edgeR image with the new design interface."""
import json
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    root=Path('D:/BioPack/formal-study-20261125');dest=root/'bulk-shared-build-01';dest.mkdir(exist_ok=False)
    context=dest/'context';context.mkdir();base_id='sha256:c080cf59db52b4b93cedd7900d4f86452146487bb0b39d74f8f9fad871ad8064'
    base='biopack/formal-bulk-base:20261125';tag='biopack/formal-bulk-shared:20261125-a01'
    for p,name in [(ROOT/'biopack/bulk_design.py','bulk_design.py'),(ROOT/'data_types/bulk_rna_observed_counts.schema.json','bulk_rna_observed_counts.schema.json'),
        (ROOT/'adapters/bulk_design/adapter.py','bulk_design_adapter.py'),(ROOT/'adapters/bulk_design/edger.R','bulk_design_edger.R')]:shutil.copyfile(p,context/name)
    shutil.copytree(ROOT/'task_specs/differential_expression/bulk_design_counts',context/'bulk_design_counts')
    prior=read_json(root/'calibration-protocol-01.json');records=[]
    for method in ('pydeseq2','edger'):
        tool=next(x['tool'].copy() for x in prior['runs'] if x['tool']['tool_id']==method+'-rna-paired')
        tool.update(tool_id=method+'-rna-design',contract_id='differential_expression/bulk_design_counts@1.0.0',
            adapter='bulk_design_adapter:'+('deseq2' if method=='pydeseq2' else 'edger'),adapter_version='0.1.0',origin='developer_authored_upstream_adapter')
        records.append(tool)
    write_json(context/'registry.json',{'tools':records});write_json(dest/'tools.json',{'tools':records})
    (context/'Dockerfile').write_text('FROM '+base+'\nCOPY bulk_design.py /opt/biopack/biopack/bulk_design.py\nCOPY bulk_design_adapter.py /opt/biopack/bulk_design_adapter.py\nCOPY bulk_design_edger.R /opt/biopack/helpers/bulk_design_edger.R\nCOPY bulk_rna_observed_counts.schema.json /opt/biopack/data_types/bulk_rna_observed_counts.schema.json\nCOPY bulk_design_counts /opt/biopack/task_specs/differential_expression/bulk_design_counts\nCOPY registry.json /opt/biopack/tools/registry.json\n')
    write_json(dest/'context-manifest.json',{str(p.relative_to(context)):sha256(p) for p in context.rglob('*') if p.is_file()})
    row=dict(status='started',base_image_id=base_id,stage='development_build',origin='developer_authored',algorithm_modified=False,model_calls=0,context_sha256=sha256(dest/'context-manifest.json'));start=time.monotonic()
    try:
        with process.runtime_session():
            process.run(['docker','tag',base_id,base],check=True)
            cmd=['docker','build','--network','none','--progress','plain','-t',tag,str(context)];row['command']=cmd
            with (dest/'build.log').open('w',encoding='utf-8') as log:r=process.run(cmd,stdout=log,stderr=process.STDOUT,timeout=300)
            row['returncode']=r.returncode;require(r.returncode==0,'E_BUILD','Build failed; inspect log')
            info=json.loads(process.check_output(['docker','inspect',tag],text=True))[0];row.update(status='passed',image_id=info['Id'],image_size_bytes=info['Size'],image_tag=tag)
    except Exception as exc:row.update(status='failed',error=str(exc))
    row['elapsed_seconds']=time.monotonic()-start;write_json(dest/'receipt.json',row);print(json.dumps(row,indent=2))


if __name__=='__main__':main()
