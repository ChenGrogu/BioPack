"""Copy source from an unstarted owned container; never execute a method."""
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require


def main():
    out=ROOT/'artifacts/training-recovery-20261127/scpred-seed-source-audit-01';out.mkdir(exist_ok=False)
    lock_path=ROOT/'artifacts/training-recovery-20261127/recovered-scpred-seed-selection-01/lock.json'
    lock=read_json(lock_path); image=lock['image_id'];owner=uuid.uuid4().hex;name='biopack-source-audit-'+owner
    sources=['generated_adapter.py','helpers/scpred_run.R']
    context=ROOT/'artifacts/failure-completion-20261127/full-replay-01/scpred__full_recovery/repair-00/context'
    report=dict(status='running_source_copy',image_id=image,owner=owner,container=name,
        lock_sha256=sha256(lock_path),started_utc=datetime.now(timezone.utc).isoformat(),
        new_scientific_fits=0,container_started=False,files=[],cleanup=None)
    def save():write_json(out/'report.json',report)
    save()
    with process.runtime_session():
        created=False
        try:
            cmd=['docker','create','--name',name,'--label','biopack.source.audit='+owner,'--network','none','--read-only',
                 '--user','65532:65532','--cap-drop','ALL','--security-opt','no-new-privileges','--entrypoint','/bin/true',image]
            result=process.run(cmd,capture_output=True,text=True,timeout=30)
            require(result.returncode==0,'E_RUNTIME',result.stderr);created=True
            report['container_id']=result.stdout.strip();save()
            for source in sources:
                target=out/'source'/source;target.parent.mkdir(parents=True,exist_ok=True)
                result=process.run(['docker','cp',name+':/opt/biopack/'+source,str(target)],capture_output=True,text=True,timeout=30)
                require(result.returncode==0,'E_COPY',result.stderr)
                require(sha256(target)==sha256(context/source),'E_SOURCE','Image source differs from recorded generated context')
                lines=target.read_text(encoding='utf8').splitlines()
                report['files'].append(dict(source='/opt/biopack/'+source,path=str(target),sha256=sha256(target),
                    context_sha256=sha256(context/source),seed_lines=[dict(line=i,text=line.strip()) for i,line in enumerate(lines,1) if 'seed' in line]))
            report.update(status='passed_source_copy_and_binding',
                interpretation='Static request-to-R-to-PCA/training/prediction seed path. Actual seed-sensitive outcomes require the six independently checked fits.')
        except Exception as exc:report.update(status='failed',code=getattr(exc,'code','E_AUDIT'),error=str(exc))
        finally:
            if created:
                info=process.run(['docker','inspect',name],capture_output=True,text=True,timeout=30)
                if info.returncode==0:
                    state=json.loads(info.stdout)[0]
                    require(state['Config']['Labels'].get('biopack.source.audit')==owner and state['Image']==image
                            and not state['State']['Running'],'E_OWNERSHIP','Retain unexpected container')
                    report['observed_state']=state['State']
                    removed=process.run(['docker','rm',name],capture_output=True,text=True,timeout=30)
                    report['cleanup']=dict(returncode=removed.returncode)
                else:report['cleanup']=dict(status='inspect_failed_container_retained',returncode=info.returncode)
            report['ended_utc']=datetime.now(timezone.utc).isoformat();save()
    print(report['status'],flush=True)


if __name__=='__main__':main()
