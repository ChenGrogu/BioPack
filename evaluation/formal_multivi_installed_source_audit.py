"""Read package files from an unstarted fixed-image container; no fitting."""
import json
from pathlib import Path
import sys
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,write_json,sha256,require


def main():
    out=ROOT/'artifacts/formal-recovery-20261126/multivi-installed-source-audit-01';out.mkdir(exist_ok=False)
    image='sha256:936be2b475cbfd975543689486e7f0f3b8d0685d27e41fa02a88a6a85cbf8927'
    owner=uuid.uuid4().hex;name='biopack-source-audit-'+owner
    report=dict(status='reading_unstarted_image',image_id=image,container_started=False,scientific_fits=0,
                driver_sha256=sha256(__file__),files=[],cleanup='not_created')
    write_json(out/'report.json',report)
    with process.runtime_session():
        created=False
        try:
            p=process.run(['docker','create','--name',name,'--label','biopack.source.audit='+owner,
                           '--network','none','--entrypoint','true',image],capture_output=True,text=True,timeout=30)
            require(p.returncode==0,'E_SOURCE_READ',p.stderr);created=True
            paths={'generated_adapter.py':'/opt/biopack/generated_adapter.py',
                   'mudata':'/usr/local/lib/python3.11/site-packages/mudata',
                   'anndata':'/usr/local/lib/python3.11/site-packages/anndata',
                   'scvi':'/usr/local/lib/python3.11/site-packages/scvi',
                   'scanpy_simple.py':'/usr/local/lib/python3.11/site-packages/scanpy/preprocessing/_simple.py'}
            for target,source in paths.items():
                p=process.run(['docker','cp',name+':'+source,str(out/target)],capture_output=True,text=True,timeout=60)
                require(p.returncode==0,'E_SOURCE_READ',p.stderr)
            require(sha256(out/'generated_adapter.py')=='adc906d42b12ec5a9518be1be310b6f5572801d4a74993d75fb6167d009c1065','E_SOURCE','Executed adapter identity mismatch')
            report.update(status='passed_source_identity_only',files=[dict(path=p.relative_to(out).as_posix(),sha256=sha256(p),bytes=p.stat().st_size)
                         for p in sorted(out.rglob('*')) if p.is_file() and p.name!='report.json'])
        except Exception as exc:report.update(status='failed_source_audit',code=getattr(exc,'code','E_SOURCE_READ'),error=str(exc))
        finally:
            if created:
                p=process.run(['docker','inspect','--format','{{json .Config.Labels}}',name],capture_output=True,text=True,timeout=30)
                require(p.returncode==0 and json.loads(p.stdout).get('biopack.source.audit')==owner,'E_OWNERSHIP','Temporary source container ownership mismatch')
                p=process.run(['docker','rm',name],capture_output=True,text=True,timeout=30)
                report['cleanup']='removed_owned_unstarted_container' if p.returncode==0 else 'failed_retained_unstarted_container'
            write_json(out/'report.json',report)
    print(report['status'],len(report['files']),flush=True)


if __name__=='__main__':main()
