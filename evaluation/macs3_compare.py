"""Frozen independent native narrowPeak comparator, fixed before generation."""
import json
from pathlib import Path
import numpy as np
import pandas as pd


def compare(actual,reference):
    actual=Path(actual);reference=Path(reference);result=json.loads((actual/'result.json').read_text())
    a=pd.read_csv(actual/result['outputs']['core']['path'],sep='\t',dtype={'chrom':str})
    p=reference/'native_peaks.narrowPeak'
    b=pd.read_csv(p,sep='\t',header=None,names=['chrom','start','end','name','display','strand','fold','logp','logq','summit']) if p.stat().st_size else pd.DataFrame(columns=['chrom','start','end','fold','logp','logq'])
    b=b.sort_values(['chrom','start','end'],kind='stable').reset_index(drop=True)
    assert len(a)==len(b) and a.peak_id.is_unique
    for c in ['chrom','start','end']:np.testing.assert_array_equal(a[c],b[c])
    assert a.score_kind.eq('macs3_fold_enrichment').all() and a.assembly.eq('GRCh38').all()
    for public,native in [('score','fold'),('pvalue','logp'),('qvalue','logq')]:
        values=b[native].astype(float).to_numpy()
        expected=values if public=='score' else np.where(values>=0,np.power(10.,-values),np.nan)
        np.testing.assert_allclose(a[public],expected,rtol=1e-6,atol=1e-12,equal_nan=True)
    return dict(status='passed',peaks=len(a),coordinates='exact native peaks in lexical order',rtol=1e-6,atol=1e-12,
        statistical_units='MACS3 summit fold enrichment and basewise native adjusted probability, not replicate-level condition significance')
