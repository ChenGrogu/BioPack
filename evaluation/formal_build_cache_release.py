"""One recorded pre-comparison cleanup of unused dedicated-builder cache.

Image identifiers must remain unchanged. This never calls image/system prune,
deletes data, changes a scientific request or records an experimental success.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from evaluation.formal_runtime_memory_recovery import no_user_jobs


def main():
    ssd=ROOT/'artifacts/formal-recovery-20261126'
    out=ssd/'unused-build-cache-release-01';out.mkdir(exist_ok=False)
    record=dict(status='preparing',started_utc=datetime.now(timezone.utc).isoformat(),
        driver_sha256=sha256(__file__),action='docker builder prune --force --filter until=1h',
        scope='Unused build cache on the dedicated BioPack daemon; not images, data, volumes or container results',
        human_intervention='Developer host maintenance before any formal generation; not human expert packaging time',
        new_scientific_fits=0)
    write_json(out/'report.json',record)
    try:
        batch=read_json(ssd/'heldout-batch-plan-03/batch.json')
        require(batch['actual_generation_attempts']==0,'E_PROTOCOL','No cache maintenance after formal comparison begins')
        require(process.wsl_distribution()=='BioPack-Annotation-20261125','E_RUNTIME','Only the dedicated study backend is authorized')
        no_user_jobs()
        def command(args):
            p=process.run(args,capture_output=True,text=True,timeout=60)
            require(p.returncode==0,'E_RUNTIME',f'Read-only command failed: {args[:3]}')
            return p.stdout
        with process.runtime_session():
            before=set(command(['docker','image','ls','--no-trunc','--quiet']).split())
            df=command(['docker','system','df','--format','{{json .}}'])
            stats=[json.loads(line) for line in df.splitlines()]
            cache=next(r for r in stats if r['Type']=='Build Cache')
            require(str(cache['Active'])=='0','E_ACTIVE_JOB','An active build cache exists; defer maintenance')
            record.update(image_ids_before=sorted(before),docker_disk_before=stats,
                          host_free_before={d:shutil.disk_usage(d+':/').free for d in ('C','D','E')})
            write_json(out/'report.json',record);start=time.monotonic()
            with (out/'prune.log').open('w',encoding='utf8') as log:
                p=process.run(['docker','builder','prune','--force','--filter','until=1h'],stdout=log,stderr=process.STDOUT,timeout=180)
            record.update(returncode=p.returncode,elapsed_seconds=time.monotonic()-start,log_sha256=sha256(out/'prune.log'))
            after=set(command(['docker','image','ls','--no-trunc','--quiet']).split())
            record.update(image_ids_after=sorted(after),images_unchanged=before==after,
                          docker_disk_after=[json.loads(line) for line in command(['docker','system','df','--format','{{json .}}']).splitlines()],
                          host_free_after={d:shutil.disk_usage(d+':/').free for d in ('C','D','E')})
            require(p.returncode==0 and before==after,'E_MAINTENANCE','Cache cleanup failed or image inventory changed')
        record['status']='passed_cache_maintenance_only'
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_MAINTENANCE'),error=str(exc))
    write_json(out/'report.json',record);print(record['status'])


if __name__=='__main__':main()
