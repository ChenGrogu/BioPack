"""Identity, abstention and native probability comparison fixed before generation."""
import json
from pathlib import Path
import numpy as np
import pandas as pd


def compare(actual,reference):
    actual=Path(actual);reference=Path(reference);r=json.loads((actual/'result.json').read_text())
    a=pd.read_csv(actual/r['outputs']['core']['path'],sep='\t',dtype=str,keep_default_na=False)
    b=pd.read_csv(reference/'reference.tsv',sep='\t',dtype={'object_id':str,'native_label':str})
    np.testing.assert_array_equal(a.object_id,b.object_id)
    unassigned=b.native_label.eq('unassigned')
    np.testing.assert_array_equal(a.label,b.native_label.mask(unassigned,''))
    np.testing.assert_array_equal(a.assignment_status,np.where(unassigned,'unassigned','assigned'))
    assert a.score_kind.eq('scpred_class_probability').all()
    np.testing.assert_allclose(a.score.astype(float),b.max_probability,rtol=1e-6,atol=1e-8)
    return dict(status='passed',cells=len(a),labels_and_abstention='exact',rtol=1e-6,atol=1e-8,score='native class probability; no calibration or biological-truth claim')
