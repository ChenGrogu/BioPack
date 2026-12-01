"""Prepare the pinned upstream Python implementation; no adapter generation."""
from datetime import datetime, timezone
from pathlib import Path
import json
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require


def main():
    base = ROOT / 'artifacts/gpb-prospective-20261129'
    source = read_json(base / 'pyscn-source-01/source.json')
    out = base / 'pyscn-native-environment-02'
    out.mkdir(exist_ok=False)
    parent = 'sha256:85e4563643a937b80d9e88b441f5349ba29e13a2f2d374ec41cae15a78d1558c'
    report = dict(status='preparing', started_utc=datetime.now(timezone.utc).isoformat(),
        commit=source['commit'], repository=source['repository'], base_image=parent,
        source_status='fixed upstream development revision; not publication-original or a release-tag claim',
        previous_attempt='01 failed: upstream VCS installation needs git absent from base. Install git in the build container; original source unchanged.', adapter_generated=False, scientific_analysis='not_run', driver_sha256=sha256(__file__))
    save = lambda: write_json(out / 'report.json', report)
    save(); tick = time.monotonic()
    try:
        with process.runtime_session():
            require(not process.check_output(['docker','ps','-q'], text=True, timeout=30).strip(), 'E_ACTIVE_JOB', 'Serial execution only')
            tag = 'biopack/pyscn-native-base:85e4563643a9'
            inspect = process.run(['docker','image','inspect',tag,'--format','{{.Id}}'], capture_output=True, text=True, timeout=30)
            require(inspect.returncode != 0 or inspect.stdout.strip() == parent, 'E_IMAGE', 'Do not repoint another image tag')
            process.run(['docker','tag',parent,tag], check=True, timeout=30)
            require(process.check_output(['docker','image','inspect',tag,'--format','{{.Id}}'],text=True,timeout=30).strip()==parent,'E_IMAGE','Pinned parent mismatch')
            context = out / 'build-context'; context.mkdir()
            # VCS installation preserves upstream SCM-derived version metadata.
            # No controller files, model settings or credentials enter this context.
            docker = f'''FROM {tag}
USER root
RUN apt-get update && apt-get install -y --no-install-recommends git
RUN python -m pip install --no-cache-dir "pySingleCellNet @ git+https://github.com/{source['repository']}.git@{source['commit']}"
USER 65532:65532
'''
            (context / 'Dockerfile').write_text(docker, encoding='utf-8')
            write_json(out / 'plan.json', dict(commit=source['commit'], parent=parent, timeout_seconds=1800,
                build_network=True, analysis_network=False, files={'Dockerfile':sha256(context/'Dockerfile')},
                dependency_policy='Reuse installed dependencies satisfying upstream requirements; capture exact final inventory, not a fully locked rebuild claim'))
            report.update(status='building', plan_sha256=sha256(out/'plan.json')); save()
            with (out/'build.log').open('w',encoding='utf-8') as log:
                r=process.run(['docker','build','--pull=false','--progress','plain','--iidfile',str(out/'image-id.txt'),str(context)],stdout=log,stderr=process.STDOUT,timeout=1800)
            require(r.returncode==0,'E_BUILD','Native build failed; preserve log')
            image=(out/'image-id.txt').read_text().strip()
            code='import json,importlib.metadata as m,pathlib,hashlib; d=m.distribution("pySingleCellNet"); p=pathlib.Path(d.locate_file("pySingleCellNet/tools/classifier.py")); print(json.dumps({"version":d.version,"direct_url":json.loads(d.read_text("direct_url.json")),"classifier_sha256":hashlib.sha256(p.read_bytes()).hexdigest(),"packages":{x.metadata["Name"]:x.version for x in m.distributions()}}))'
            r=process.run(['docker','run','--rm','--network','none','--read-only','--user','65532:65532','--entrypoint','python',image,'-c',code],capture_output=True,text=True,timeout=60)
            require(r.returncode==0,'E_INVENTORY',r.stderr[-1200:]); inventory=json.loads(r.stdout)
            expected=next(x['sha256'] for x in source['files'] if x['path']=='src/pySingleCellNet/tools/classifier.py')
            require(inventory['classifier_sha256']==expected and inventory['direct_url']['vcs_info']['commit_id']==source['commit'],'E_SOURCE','Installed source does not match fixed entrypoint')
            write_json(out/'inventory.json',inventory)
            report.update(status='built_native_environment_not_analysis',image_id=image,
                measured_version=inventory['version'],inventory_sha256=sha256(out/'inventory.json'))
    except Exception as exc:
        report.update(status='failed',code=getattr(exc,'code','E_ENVIRONMENT'),error=str(exc))
    report.update(elapsed_seconds=time.monotonic()-tick, ended_utc=datetime.now(timezone.utc).isoformat());save()
    print(report['status'], flush=True)


if __name__=='__main__': main()
