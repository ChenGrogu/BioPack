"""Read existing failed fidelity evidence; never change its comparator/result."""
from datetime import datetime,timezone
from pathlib import Path
import sys
import numpy as np
import pandas as pd
import anndata as ad
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require


def main():
    root=ROOT/'artifacts/formal-recovery-20261126'
    out=root/'multivi-fidelity-investigation-01';out.mkdir(exist_ok=False)
    source=root/'multiome-original-references-03/report.json'
    before=sha256(source);report=read_json(source);rows=[]
    for row in report['runs']:
        ref=Path(row['output']);adapter=ref/'adapter-result-copy'
        p=read_json(adapter/'provenance.json');result=read_json(adapter/'result.json')
        original_analysis=next(r for r in read_json(row['analysis_report'])['runs'] if r['dataset']==row['dataset'])
        original=Path(original_analysis['output'])
        a=ad.read_h5ad(adapter/result['outputs']['core']['path'])
        b=pd.read_csv(ref/'reference.tsv',sep='\t',index_col=0)
        require(a.obs_names.equals(b.index),'E_ID','Object order differs')
        features={role:bool(np.array_equal(pd.read_csv(adapter/(role+'_features.tsv'),sep='\t',dtype=str).feature_id,
                        pd.read_csv(ref/(role+'_features.txt'),header=None,dtype=str)[0])) for role in ('rna','atac')}
        delta=np.asarray(a.X,dtype=float)-b.to_numpy()
        tolerance=1e-5+1e-4*np.abs(b.to_numpy())
        rows.append(dict(dataset=row['dataset'],original_fidelity_status=row['status'],
            request_bytes_equal=sha256(row['request'])==sha256(ref/'original-request.json')==p['request_sha256'],
            input_receipts_equal=all(item['sha256']==p['inputs'][role]['sha256'] for role,item in
                 zip(('rna','atac','pairs'),row['input_staging'])),
            image_id=p['image'],requested_resources=p['requested_resources'],
            source_entrypoint=p['entrypoint'],adapter_sha256=p['adapter_sha256'],
            identity_order_exact=True,feature_order_exact=features,shape=list(a.shape),
            finite=bool(np.isfinite(a.X).all() and np.isfinite(b.to_numpy()).all()),
            original_tolerance=dict(rtol=1e-4,atol=1e-5),
            violating_elements=int(np.count_nonzero(np.abs(delta)>tolerance)),total_elements=int(delta.size),
            maximum_absolute_difference=float(np.max(np.abs(delta))),
            reference_sha256=sha256(ref/'reference.tsv'),adapter_sha256_output=sha256(adapter/result['outputs']['core']['path']),
            original_record=read_json(ref/'record.json'),
            adapter_history_entries=len(read_json(original/'training-history.json')),
            reference_history_entries=len(read_json(ref/'reference-history.json')),
            actual_training_epochs=None))
    require(sha256(source)==before,'E_SOURCE_CHANGED','Original report changed during audit')
    result=dict(status='completed_existing_output_audit_failure_not_resolved',captured_utc=datetime.now(timezone.utc).isoformat(),
        source_report=str(source),source_report_sha256=before,driver_sha256=sha256(__file__),runs=rows,
        new_scientific_fits=0,original_results_modified=False,comparator_modified=False,
        observed_code_differences=['Adapter sets the global scientific seed before data-object preparation; original reference sets it after MuData construction.',
                                   'Original native command sets PYTHONHASHSEED=17; adapter transport does not explicitly set it.'],
        causal_conclusion='Unknown. Source-level differences are hypotheses, not demonstrated causes. No tolerance relaxation, axis alignment or replacement reference is accepted.',
        next_check='In the same pinned image, compare pre-training data, RNG states and initialized weights for exact unmodified entrypoints; keep heavy experiment queues serial.',
        sources=['https://docs.pytorch.org/docs/2.7/notes/randomness.html','https://docs.scvi-tools.org/en/1.4.2/api/reference/scvi._settings.ScviConfig.html'])
    write_json(out/'report.json',result)
    print([(r['dataset'],r['original_fidelity_status'],r['maximum_absolute_difference']) for r in rows])


if __name__=='__main__':main()
