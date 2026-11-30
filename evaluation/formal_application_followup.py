"""Bounded continuation of the two authorized application-paper cases."""
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from formal_application_execute import main as package_case
from formal_application_verify import main as verify_case


def main():
    root=Path('D:/BioPack/formal-study-20261125');out=root/'application-full-followup-01';out.mkdir(exist_ok=False)
    record=dict(status='waiting_for_analysis_paper_packaging',driver_sha256=sha256(__file__),stages=[],formal_heldout=False)
    write_json(out/'batch.json',record);start=time.monotonic()
    try:
        state=root/'application-full-analysis-01/state.json'
        while not state.exists() or read_json(state).get('status')=='running':
            require(time.monotonic()-start<21600,'E_UPSTREAM_TIMEOUT','Six-hour application packaging wait exceeded')
            time.sleep(10)
        for name,fn in [('analysis_independent_checks',lambda:verify_case('analysis')),
                        ('wet_dry_packaging',lambda:package_case('wet_dry')),
                        ('wet_dry_independent_checks',lambda:verify_case('wet_dry'))]:
            row=dict(stage=name,status='running');record['stages'].append(row);record['status']='running';write_json(out/'batch.json',record)
            tick=time.monotonic()
            try:fn();row['status']='finished_check_stage_report'
            except Exception as exc:row.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
            row['elapsed_seconds']=time.monotonic()-tick;write_json(out/'batch.json',record);print(name,row['status'],flush=True)
        record['status']='finished_check_stage_reports'
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
    record['elapsed_seconds']=time.monotonic()-start;write_json(out/'batch.json',record)


if __name__=='__main__':main()
