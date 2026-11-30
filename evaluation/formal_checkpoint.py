"""Immutable snapshots of evolving experiment reports, never synthetic results."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json,write_json,sha256,require

REPORTS={
 'annotation_docker':'annotation-analysis-02/report.json',
 'annotation_original':'annotation-references-02/report.json',
 'annotation_sif':'annotation-sif-analysis-01/report.json',
 'bulk_rna_docker':'bulk-analysis-01/report.json',
 'bulk_rna_original':'bulk-references-01/report.json',
 'bulk_rna_sif':'bulk-sif-analysis-01/report.json',
 'atac_docker':'atac-binary-analysis-01/report.json',
 'atac_original_initial':'atac-binary-references-01/report.json',
 'atac_original_recovery':'atac-reference-recovery-01/report.json',
 'atac_sif_initial':'atac-extra-sif-analysis-01/report.json',
 'atac_sif_recovery':'atac-extra-sif-analysis-02/report.json',
 'spatial_docker':'spatial-analysis-02/report.json',
 'spatial_original_comparison':'spatial-comparison-02/report.json',
 'spatial_sif':'spatial-extra-sif-analysis-01/report.json',
 'multivi_docker':'multiome-analysis-02/report.json',
 'added_datasets':'arena-added-analysis-01/report.json',
 'added_original':'arena-added-references-01/report.json',
 'bulk_atac_whole_bams':'bulk-atac-primary-run-02/data/report.json',
 'bulk_atac_inputs':'bulk-atac-requests-02/report.json',
 'macs3_k562_native_failure':'macs3-streamed-original-references-01/report.json',
 'macs3_gm_native':'macs3-heldout-original-references-01/report.json',
 'macs3_gm_cache_failure':'macs3-heldout-original-references-02/report.json',
 'macs3_gm_disk_cache_recovery':'macs3-heldout-original-references-03/report.json',
 'scpred_native':'scpred-original-references-02/report.json',
 'limma_native':'limmavoom-original-references-01/report.json',
 'pycis_native':'pycistopic-original-references-03/report.json',
 'development_full':'experiment-calibration-04/full.external-judge.json',
 'development_generic':'experiment-calibration-04/generic_agent.external-judge.json',
 'development_ablation':'experiment-calibration-04/no_internal_semantic_checks.external-judge.json',
 'application_analysis':'application-full-analysis-verification-01/report.json',
 'application_wet_dry':'application-full-wet_dry-verification-01/report.json',
 'application_wet_dry_recovery':'application-full-wet_dry-verification-02/report.json',
 'application_summary':'application-full-summary-01/report.json',
 'semantic_diagnostics':'semantic-analysis-01/report.json',
 'classification':'classification-analysis-01/report.json',
 'native_temporary_storage':'native-scratch-environments-01/report.json',
 'bounded_sif_conversion':'bounded-sif-calibration-01/report.json',
 'complete_fragments_download':'fragments-downloads-01/downloads.json',
 'fragment_qc_native':'fragment-qc-original-references-01/report.json',
 'serial_recovery':'serial-recovery-batch-02/batch.json',
 'heldout_batch':'heldout-batch-plan-02/batch.json',
}


def capture(study,label):
    require(re.fullmatch('[a-zA-Z0-9_-]{1,60}',label),'E_PATH','Path-safe checkpoint label required')
    out=study/('checkpoint-'+label);out.mkdir(exist_ok=False);rows=[]
    for key,path in REPORTS.items():
        p=study/path
        row=dict(evidence_id=key,source_report=str(p),status='not_run',snapshot=None)
        if p.exists():
            # Parse exactly the bytes captured, so a concurrently advancing
            # report cannot give a status that differs from this checksum.
            content=p.read_bytes();target=out/(key+'.json');target.write_bytes(content)
            doc=read_json(target)
            row.update(status=doc.get('status','status_not_recorded'),snapshot=target.name,snapshot_sha256=sha256(target))
            cases=doc.get('runs',[])
            if isinstance(cases,list):
                row['recorded_rows']=len(cases)
                row['row_statuses']={s:sum(r.get('status')==s for r in cases) for s in sorted({r.get('status','missing') for r in cases})}
            row['planned_rows']=doc.get('planned')
        rows.append(row)
    record=dict(version='1.0.0',captured_utc=datetime.now(timezone.utc).isoformat(),status='progress_snapshot_not_final_acceptance',reports=rows,
        formal_heldout_generation_started=(study/'heldout-comparison-01').exists(),
        human_baseline=dict(status='not_run',reason='User retains comparison and will arrange real independent operators'),
        independent_classification_label_review='pending',
        denominator_policy='Do not sum retries, runtime repeats or comparisons as independent method/input pairs. Rows here are report inventories, not publication success rates.',
        unmeasured_model_cost=None,direct_host_hpc='not_run',driver_sha256=sha256(__file__))
    write_json(out/'index.json',record);return dict(path=str(out/'index.json'),sha256=sha256(out/'index.json'),reports=len(rows))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--study',type=Path,default=Path('D:/BioPack/formal-study-20261125'));p.add_argument('--label',required=True);a=p.parse_args();print(capture(a.study,a.label))
