"""Predeclared original-edgeR comparison, with filtered genes retained explicitly."""
from pathlib import Path
import json
import numpy as np
import pandas as pd


def compare(output, reference, request=None):
    output, reference = Path(output), Path(reference)
    result = pd.read_csv(output/'differential.tsv', sep='\t', dtype={'feature_id':str,'tested':str})
    native = pd.read_csv(reference/'native_differential.tsv', sep='\t', dtype={'feature_id':str,'tested':str})
    assert list(result.feature_id) == list(native.feature_id), 'Feature identity/order changed'
    tested = native.tested.str.lower().eq('true').to_numpy()
    assert set(result.tested) <= {'true','false'}
    np.testing.assert_array_equal(result.tested.eq('true'), tested)
    mapping = {'log2_fold_change':'logFC','log_cpm':'logCPM','likelihood_ratio':'LR','p_value':'PValue','p_adjusted':'FDR'}
    for common, original in mapping.items():
        actual = pd.to_numeric(result[common], errors='raise').to_numpy()
        expected = pd.to_numeric(native[original], errors='raise').to_numpy()
        assert np.isnan(actual[~tested]).all(), 'Filtered genes must not have invented statistics'
        assert np.isfinite(actual[tested]).all(), 'Nonfinite tested statistics'
        np.testing.assert_allclose(actual, expected, rtol=1e-6, atol=1e-8, equal_nan=True)
    for key in ('p_value','p_adjusted'):
        assert result.loc[tested,key].between(0,1).all()
    normalization = pd.read_csv(output/'normalization.tsv', sep='\t')
    refnorm = pd.read_csv(reference/'native_normalization.tsv', sep='\t')
    assert list(normalization.sample_id) == list(refnorm.sample_id)
    for column in ('library_size','normalization_factor'):
        np.testing.assert_allclose(normalization[column],refnorm[column],rtol=1e-7,atol=1e-8)
    return dict(status='passed',genes=len(native),tested=int(tested.sum()),samples=len(refnorm),rtol=1e-6,atol=1e-8,
                scope='Same fixed original edgeR call; no claim of reproducing unavailable author design/results')
