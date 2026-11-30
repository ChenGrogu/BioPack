"""Predeclared full-data scmap fidelity criteria; never compare two algorithms."""
from pathlib import Path
import numpy as np
import pandas as pd
from biopack.common import require,sha256

RTOL=1e-10
ATOL=1e-12


def compare(actual,reference):
    actual,reference=Path(actual),Path(reference)
    def table(path):return pd.read_csv(path,sep='\t',dtype=str,keep_default_na=False)
    a=table(actual/'annotations.tsv');b=table(reference/'original.tsv')
    fields=['object_id','label','assignment_status','score_kind']
    require(len(b)>0 and a.object_id.is_unique and b.object_id.is_unique and a[fields].equals(b[fields]),'E_REFERENCE','Annotation identity/label/status differs')
    require(a.score.eq('').equals(b.score.eq('')),'E_REFERENCE','Score nullness differs')
    keep=b.score.ne('');av=a.loc[keep,'score'].astype(float);bv=b.loc[keep,'score'].astype(float)
    require(np.isfinite(av).all() and np.isfinite(bv).all() and np.allclose(av,bv,rtol=RTOL,atol=ATOL),'E_REFERENCE','Native consensus similarity differs')
    fa=table(actual/'reference_features.tsv');fb=table(reference/'reference_features.tsv')
    require(fa[['feature_id','selected']].equals(fb[['feature_id','selected']]),'E_REFERENCE','Reference feature selection differs')
    require(fa.score.eq('').equals(fb.score.eq('')),'E_REFERENCE','Feature score nullness differs')
    keepf=fb.score.ne('')
    require(np.allclose(fa.loc[keepf,'score'].astype(float),fb.loc[keepf,'score'].astype(float),rtol=RTOL,atol=ATOL,equal_nan=True),'E_REFERENCE','Native feature scores differ')
    return {'status':'passed','observations':len(b),'rtol':RTOL,'atol':ATOL,
        'maximum_absolute_score_difference':float(np.max(np.abs(av-bv))) if keep.any() else None,
        'reference_sha256':{p.name:sha256(p) for p in reference.glob('*.tsv')},
        'compared':['ordered identities','native assignments and abstentions','score meaning/nullness','native similarities','reference-selected features and dropout scores']}
