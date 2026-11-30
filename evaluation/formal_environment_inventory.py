"""Measure reusable, adapter-free native environments for all comparison arms."""
import json
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import read_json,write_json,sha256,require

STUDY=Path('D:/BioPack/formal-study-20261125')
BASES=[('scpred','scpred-reference-environment-05'),('limma_voom','bulk-design-build-01'),
       ('pycistopic','pycistopic-reference-environment-02'),('macs3','macs3-reference-environment-03')]


def main():
    out=STUDY/'heldout-environment-inventory-01';out.mkdir(exist_ok=False);rows=[]
    with process.runtime_session():
        for family,folder in BASES:
            # The limma reference was already executed inside the bulk arena
            # environment; use that exact reference protocol identity.
            source=STUDY/(('limmavoom-original-references-01/protocol.json') if family=='limma_voom' else folder+'/receipt.json')
            build=read_json(source);image=build['image_id'];start=time.monotonic()
            row=dict(family=family,image_id=image,source_receipt=str(source),source_sha256=sha256(source),status='not_run',
                     generated_heldout_adapter_in_base=False)
            dest=out/family;dest.mkdir()
            try:
                info=json.loads(process.check_output(['docker','image','inspect',image],timeout=45))[0]
                require(info['Id']==image,'E_IMAGE','Unexpected base');row['image_size_bytes']=info['Size']
                prefix=['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--cap-drop','ALL',
                        '--security-opt','no-new-privileges','--cpus','1','--memory','512m','--tmpfs','/tmp:rw,size=64m','-e','HOME=/tmp']
                code="import json,sys,importlib.metadata as m;print(json.dumps({'python':sys.version,'packages':dict(sorted((d.metadata['Name'],d.version) for d in m.distributions() if d.metadata.get('Name')))}))"
                commands=[('bridge_python',['python','-c',code])]
                if family=='pycistopic':commands.append(('native_python',['/opt/reference-env/bin/python','-I','-c',code]))
                if family in ('scpred','limma_voom'):
                    commands.append(('R',['Rscript','--vanilla','-e',"p<-installed.packages();write.table(p[,c('Package','Version','LibPath')],stdout(),sep='\\t',row.names=FALSE,quote=FALSE)"]))
                if family=='macs3':commands.append(('macs3',['macs3','--version']))
                row['inventories']={}
                for label,argv in commands:
                    cmd=prefix+['--entrypoint',argv[0],image,*argv[1:]]
                    p=process.run(cmd,capture_output=True,timeout=90)
                    (dest/(label+'.stdout')).write_bytes(p.stdout);(dest/(label+'.stderr')).write_bytes(p.stderr)
                    require(p.returncode==0,'E_INVENTORY','Version probe failed: '+label)
                    row['inventories'][label]=dict(command=cmd,path=str(dest/(label+'.stdout')),sha256=sha256(dest/(label+'.stdout')))
                row['status']='passed'
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_INVENTORY'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-start;rows.append(row)
            write_json(out/'report.json',dict(status='running',runs=rows));print(family,row['status'],flush=True)
    write_json(out/'report.json',dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',runs=rows,
        scope='Measured warm native environments, identical per method in Full/Generic/ablation/expert arms. Source/native-environment preparation costs remain separate. These inventories are not scientific tests or cold source-to-container success.',
        official_base_only_claim=False,manual_expert_results='not_run',driver_sha256=sha256(__file__)))


if __name__=='__main__':main()
