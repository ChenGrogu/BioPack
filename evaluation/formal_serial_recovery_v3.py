"""One finite sequential development batch after the unexpected host reset.

Actual stage receipts, not successful process exit, determine outcomes. No
controlled automatic packaging starts while these scientific jobs are active.
"""
from pathlib import Path
import json
import shutil
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT,read_json,write_json,sha256,require
from evaluation.formal_runtime_memory_recovery import no_user_jobs


def idle():
    require(shutil.disk_usage('C:/').free>2*1024**3 and shutil.disk_usage(ROOT).free>3*1024**3,
            'E_HOST_STORAGE','Internal-drive reserve below serial-run threshold')
    no_user_jobs()
    with process.runtime_session():
        result=process.run(['docker','ps','-q'],capture_output=True,text=True,timeout=30)
        require(result.returncode==0 and not result.stdout.strip(),'E_ACTIVE_JOB','Another container is active; do not overlap scientific fits/conversions')


def main():
    ssd=ROOT/'artifacts/formal-recovery-20261126';out=ssd/'serial-recovery-batch-03';out.mkdir(exist_ok=False)
    phases=[
        ('second_complete_count_reference','evaluation.formal_serial_native_recovery','count_reference','bulk-atac-count-original-recovery-01/report.json'),
        ('fixed_cli_descriptor_docker_sif','evaluation.formal_atac_count_recovery','main','bulk-atac-count-analysis-03/report.json'),
        ('complete_k562_native_peaks','evaluation.formal_serial_native_recovery','k562','macs3-k562-original-references-05/report.json'),
        ('complete_multivi_native_references','evaluation.formal_multivi_ssd_references','main','multiome-original-references-03/report.json'),
        ('complete_multivi_native_sif','evaluation.formal_multivi_sif_recovery','main','multiome-sif-recovery-02/report.json')]
    files={str(ROOT/(module.replace('.','/')+'.py')):sha256(ROOT/(module.replace('.','/')+'.py')) for _,module,_,_ in phases}
    record=dict(status='waiting_for_cgs_and_seed_study',driver_sha256=sha256(__file__),files=files,stages=[],
        scheduling='One scientific fit/conversion stage at a time; verify no containers/user jobs and disk headroom before each stage',
        human_controls='not_run_waiting_real_operators',formal_heldout='not_started',planned_stages=len(phases))
    write_json(out/'report.json',record);tick=time.monotonic()
    gates=[ssd/'pycistopic-original-references-06/report.json',ssd/'atac-seed-sensitivity-01/report.json']
    try:
        while not all(p.exists() and read_json(p)['status'] in ('passed','failed','incomplete','blocked') for p in gates):
            require(time.monotonic()-tick<43200,'E_UPSTREAM_TIMEOUT','Finite12h prerequisite wait expired');time.sleep(10)
        record.update(status='running_serial_stages',upstream={str(p):dict(status=read_json(p)['status'],sha256=sha256(p)) for p in gates})
        write_json(out/'report.json',record)
        import importlib
        for name,module,entry,relative_report in phases:
            row=dict(stage=name,status='not_run',report=str(ssd/relative_report));record['stages'].append(row)
            start=time.monotonic()
            try:
                # File freeze catches development edits after this queue was created.
                for path,expected in files.items():require(sha256(path)==expected,'E_FROZEN','Queued stage implementation changed; create explicit new attempt')
                idle();row['status']='running';write_json(out/'report.json',record)
                getattr(importlib.import_module(module),entry)()
                actual=read_json(ssd/relative_report)
                row.update(status=actual['status'],report_sha256=sha256(ssd/relative_report))
            except Exception as exc:
                row.update(status='blocked' if getattr(exc,'code','').startswith(('E_HOST','E_ACTIVE','E_USER','E_FROZEN')) else 'failed',
                    code=getattr(exc,'code','E_STAGE'),error=str(exc))
                # A host/freeze issue affects all later phases, do not start more fits.
                if row['status']=='blocked':raise
            finally:
                row['elapsed_seconds']=time.monotonic()-start;write_json(out/'report.json',record)
            print(name,row['status'],flush=True)
        record['status']='finished_check_individual_stage_results'
    except Exception as exc:record.update(status='blocked_remaining_stages_not_run',code=getattr(exc,'code','E_BATCH'),error=str(exc))
    record['elapsed_seconds_including_wait']=time.monotonic()-tick
    write_json(out/'report.json',record)


if __name__=='__main__':main()
