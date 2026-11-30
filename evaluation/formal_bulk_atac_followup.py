"""Bounded continuation after full BAM preparation and the first native fit.

Holdout input choice is fixed before any generated MACS3 adapter: the two full
GM12878 libraries fit CPU trial budgets without arbitrary subsampling. The two
larger K562 libraries remain in the full bulk-ATAC development chain and logs.
"""
from pathlib import Path
import sys
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require
from formal_primary_atac_requests import main as requests
from formal_macs3_references import main as references


def main():
    root=Path('D:/BioPack/formal-study-20261125');out=root/'bulk-atac-followup-batch-01';out.mkdir(exist_ok=False)
    prep=root/'bulk-atac-primary-run-02/data/report.json'
    first=root/'macs3-streamed-original-references-01/report.json'
    chosen=['ENCFF415FEC','ENCFF646NWY']
    record=dict(status='waiting_for_active_jobs',driver_sha256=sha256(__file__),gates=[str(prep),str(first)],
        selected_holdout_inputs=chosen,choice_fixed_before_any_MACS3_generation=True,
        reason='Two distinct complete GM12878 biological libraries; public source sizes2.52/2.83GB. Budget-feasible CPU input scale, no cell/read/random subset or performance-outcome selection. Not two independent studies.',
        retained_development_inputs=['ENCFF128WZG','ENCFF534DCE'],stages=[])
    write_json(out/'batch.json',record);start=time.monotonic()
    try:
        while not all(p.exists() and read_json(p).get('status')!='running' for p in (prep,first)):
            require(time.monotonic()-start<14400,'E_UPSTREAM_TIMEOUT','Four-hour bounded upstream wait exceeded')
            time.sleep(10)
        require(read_json(prep)['status']=='passed','E_UPSTREAM','At least one complete primary BAM failed')
        record['status']='running';record['stages'].append(dict(stage='whole_bam_request_validation',status='running'));write_json(out/'batch.json',record)
        requests();full=read_json(root/'bulk-atac-requests-02/report.json')
        require(full['status']=='passed','E_INPUT','Full BAM validation failed')
        record['stages'][-1]['status']='passed';write_json(out/'batch.json',record)
        selection=root/'macs3-heldout-reference-selection-01';selection.mkdir(exist_ok=False)
        rows=[r for r in full['runs'] if r['file_id'] in chosen]
        require(len(rows)==2,'E_PROTOCOL','Both complete selected libraries must be retained')
        write_json(selection/'report.json',dict(status='passed',runs=rows,source_report=str(root/'bulk-atac-requests-02/report.json'),
            source_report_sha256=sha256(root/'bulk-atac-requests-02/report.json'),preselected_in=str(out/'batch.json'),selection_reason=record['reason']))
        record['stages'].append(dict(stage='two_full_GM12878_native_references',status='running'));write_json(out/'batch.json',record)
        references('macs3-heldout-reference-selection-01','macs3-heldout-original-references-01')
        result=read_json(root/'macs3-heldout-original-references-01/report.json')
        record['stages'][-1]['status']=result['status'];record['status']='passed' if result['status']=='passed' else 'incomplete'
    except Exception as exc:record.update(status='failed',code=getattr(exc,'code','E_EXECUTION'),error=str(exc))
    record['elapsed_seconds']=time.monotonic()-start;write_json(out/'batch.json',record);print(record,flush=True)


if __name__=='__main__':main()
