"""Fixed native label/probability comparison, never a biological accuracy claim."""
from pathlib import Path
import json
import numpy as np
import pandas as pd


def compare(actual,reference):
    actual,reference=Path(actual),Path(reference)
    result=json.loads((actual/'result.json').read_text(encoding='utf8'))
    a=pd.read_csv(actual/result['outputs']['core']['path'],sep='\t',dtype=str,keep_default_na=False)
    b=pd.read_csv(reference/'reference.tsv',sep='\t',dtype={'object_id':str,'native_label':str},keep_default_na=False)
    np.testing.assert_array_equal(a.object_id,b.object_id)
    no_reference_label=b.native_label.eq('rand')
    np.testing.assert_array_equal(a.label,b.native_label.mask(no_reference_label,''))
    np.testing.assert_array_equal(a.assignment_status,np.where(no_reference_label,'unassigned','assigned'))
    assert a.score_kind.eq('pyscn_class_probability').all()
    np.testing.assert_allclose(a.score.astype(float),b.max_probability.astype(float),rtol=1e-6,atol=1e-8)
    return dict(status='passed',cells=len(a),labels_and_random_class='exact',rtol=1e-6,atol=1e-8,
        meaning='Original RF vote probability; random-profile class preserved as absence of a reference-cell label')
