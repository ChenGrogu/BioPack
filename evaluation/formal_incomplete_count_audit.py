"""Read-only accounting of the retained full-BAM counting failure."""
from datetime import datetime,timezone
from pathlib import Path
import sys
import numpy as np
import pandas as pd
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256


def main():
    root=ROOT/'artifacts/formal-recovery-20261126';old=root/'bulk-atac-full-chain-01'
    out=root/'bulk-atac-incomplete-read-audit-01';out.mkdir(exist_ok=False)
    actual=old/'counts/ENCFF534DCE/docker';expected=old/'counts/ENCFF534DCE/original'
    a=pd.read_csv(actual/'native-counts.tsv',sep='\t',comment='#');b=pd.read_csv(expected/'reference.tsv',sep='\t',comment='#')
    assert a.Geneid.equals(b.Geneid)
    summary_a=pd.read_csv(actual/'native-counts.tsv.summary',sep='\t')
    summary_b=pd.read_csv(expected/'reference.tsv.summary',sep='\t')
    flag_path=Path('D:/BioPack/formal-study-20261125/bulk-atac-primary-run-02/data/ENCFF534DCE/flagstat.json')
    flag=read_json(flag_path);x=a.iloc[:,-1].to_numpy();y=b.iloc[:,-1].to_numpy()
    table=pd.DataFrame(dict(chrom=a.Chr,actual=x,reference=y,different=x!=y,actual_exceeds_reference=x>y))
    by_chr=table.groupby('chrom',sort=False).agg(regions=('different','size'),mismatched_regions=('different','sum'),
                   actual_overlap_counts=('actual','sum'),reference_overlap_counts=('reference','sum'),
                   actual_exceeds_reference=('actual_exceeds_reference','sum'))
    by_chr.to_csv(out/'by-chromosome.tsv',sep='\t')
    paths=[old/'report.json',actual/'result.json',actual/'provenance.json',actual/'logs/featurecounts.log',
           actual/'native-counts.tsv',actual/'native-counts.tsv.summary',actual/'input-storage-receipt.json',
           expected/'native.log',expected/'reference.tsv',expected/'reference.tsv.summary',expected/'receipt.json',flag_path,
           Path('D:/BioPack/formal-study-20261125/bulk-atac-full-chain-jobs-01/40530c1549da4b21a8be3a7160d0309f/run/input-release.json')]
    report=dict(status='completed_failure_accounting_not_repaired',captured_utc=datetime.now(timezone.utc).isoformat(),
        driver_sha256=sha256(__file__),source_files={str(p):sha256(p) for p in paths},new_scientific_fits=0,
        actual_assignment_pairs=int(summary_a.iloc[:,1].sum()),reference_assignment_pairs=int(summary_b.iloc[:,1].sum()),
        previous_full_flagstat_pairs=flag['QC-passed reads']['read1'],
        matching_region_ids=True,regions=len(a),mismatched_regions=int(np.count_nonzero(x!=y)),
        actual_exceeds_reference_regions=int(np.count_nonzero(x>y)),maximum_absolute_difference=int(np.max(np.abs(x-y))),
        original_input_copy_receipt='Source and staged BAM SHA256 matched before recorded copy release; no persistent file mismatch established',
        root_cause='Unknown; fewer pairs were accounted for by the observed native call. No disk-full, storage-fault or upstream-bug cause is asserted.',
        development_followup='New complete-input guard performs an independent full samtools flag scan; original counter and comparators remain unchanged. Six regression checks passed; image/real recovery still queued.',
        scientific_acceptance='The original failing row remains failed; native exit zero and valid output structure were insufficient')
    write_json(out/'report.json',report);print(report['status'],report['actual_assignment_pairs'],report['reference_assignment_pairs'])


if __name__=='__main__':main()
