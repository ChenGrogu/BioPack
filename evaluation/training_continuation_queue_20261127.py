"""Finite, project-owned continuation of already authorized development checks."""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, require, sha256
from biopack.study import verify_files
from evaluation.formal_serial_recovery_v3 import idle
from evaluation.pycistopic_bounded_diagnostic_v3 import main as pycis
from evaluation.recovered_scpred_seed_study import execute as seeds


def main():
    base=ROOT/'artifacts/training-recovery-20261127'
    out=base/'continuation-queue-01';out.mkdir(exist_ok=False)
    lock=base/'recovered-scpred-seed-selection-01/lock.json'
    deadline=base/'pycis-hard-deadline-01/report.json'
    transport=base/'transport-checkpoint-01/report.json'
    gate=base/'multivi-complete-01/report.json'
    paths=[Path(__file__),lock,deadline,transport,ROOT/'evaluation/pycistopic_bounded_diagnostic_v3.py',
        ROOT/'evaluation/recovered_scpred_seed_study.py',ROOT/'evaluation/bounded_native_container_v3.py',
        ROOT/'evaluation/formal_serial_recovery_v3.py']
    protocol=dict(files={str(p):sha256(p) for p in paths},started_utc=datetime.now(timezone.utc).isoformat(),
        waiting_for=str(gate),maximum_gate_wait_seconds=18000,
        stages=[dict(id='pycistopic_native_7200',output=str(base/'pycistopic-low-overhead-05'),wall_seconds=7200),
                dict(id='scpred_development_seeds',output=str(base/'recovered-scpred-seeds-01'),selection=str(lock))],
        scientific_containers='serial; original resource and safety gates before launches',
        primary_attempts_unchanged=True,model_calls=0,new_images=0)
    write_json(out/'protocol.json',protocol)
    record=dict(status='waiting_for_complete_multivi',protocol_sha256=sha256(out/'protocol.json'),stages=[])
    def save():write_json(out/'report.json',record)
    save(); started=time.monotonic()
    try:
        while True:
            doc=read_json(gate)
            if doc['status']!='running':break
            require(time.monotonic()-started<18000,'E_UPSTREAM_TIMEOUT','Finite wait for MultiVI expired')
            time.sleep(10)
        record['upstream']=dict(status=doc['status'],report_sha256=sha256(gate));save()
        for stage in protocol['stages']:
            verify_files(protocol['files']);idle()
            require(shutil.disk_usage('C:/').free>5*1024**3,'E_HOST_STORAGE','Require 5 GiB C-drive reserve for the next stage')
            row=dict(**stage,status='running');record['stages'].append(row);record['status']='running_serial_stages';save()
            begin=time.monotonic()
            if stage['id']=='pycistopic_native_7200':
                pycis(stage['output'],7200,deadline,transport)
            else:
                seeds(lock,stage['output'])
            actual=read_json(Path(stage['output'])/'report.json')
            row.update(status=actual['status'],report_sha256=sha256(Path(stage['output'])/'report.json'),elapsed_seconds=time.monotonic()-begin)
            save();print(stage['id'],row['status'],flush=True)
        verify_files(protocol['files']);record['status']='finished_check_individual_stage_results'
    except Exception as exc:
        record.update(status='blocked_remaining_not_run',code=getattr(exc,'code','E_QUEUE'),error=str(exc))
    record['ended_utc']=datetime.now(timezone.utc).isoformat();save();print(record['status'],flush=True)


if __name__=='__main__':main()
