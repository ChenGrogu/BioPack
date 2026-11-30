"""Predeclared original-method comparison for SingleR's actual output fields."""
from pathlib import Path
import numpy as np
import pandas as pd
from biopack.common import require, sha256

RTOL = 1e-10
ATOL = 1e-12


def _table(path):
    return pd.read_csv(path, sep='\t', dtype=str, keep_default_na=False)


def compare(actual, reference):
    actual, reference = Path(actual), Path(reference)
    a = _table(actual / 'annotations.tsv')
    b = _table(reference / 'original.tsv')
    identity = ['object_id', 'label', 'assignment_status', 'score_kind']
    require(set(identity + ['score']) <= set(a) and set(identity + ['score']) <= set(b),
            'E_REFERENCE', 'Missing annotation fields')
    require(len(b) > 0 and b.object_id.is_unique and a.object_id.is_unique,
            'E_REFERENCE', 'Empty or duplicate identities')
    require(a[identity].equals(b[identity]), 'E_REFERENCE', 'Identity, order, label, status or score meaning differs')
    require(a.score.eq('').equals(b.score.eq('')), 'E_REFERENCE', 'Score nullness differs')
    valid = b.score.ne('')
    av, bv = a.loc[valid, 'score'].astype(float), b.loc[valid, 'score'].astype(float)
    require(np.isfinite(av).all() and np.isfinite(bv).all(), 'E_REFERENCE', 'Nonfinite score')
    require(np.allclose(av, bv, rtol=RTOL, atol=ATOL), 'E_REFERENCE', 'Annotation margin differs')
    pruning_a, pruning_b = _table(actual / 'pruning.tsv'), _table(reference / 'pruning.tsv')
    require(pruning_a.equals(pruning_b), 'E_REFERENCE', 'Native pruning diagnostic differs')
    scores_a, scores_b = _table(actual / 'scores.tsv'), _table(reference / 'scores.tsv')
    require(scores_a.columns.equals(scores_b.columns) and scores_a.object_id.equals(scores_b.object_id),
            'E_REFERENCE', 'Full score identity differs')
    ax, bx = scores_a.iloc[:, 1:].astype(float).to_numpy(), scores_b.iloc[:, 1:].astype(float).to_numpy()
    require(np.isfinite(ax).all() and np.isfinite(bx).all(), 'E_REFERENCE', 'Nonfinite full score')
    require(np.allclose(ax, bx, rtol=RTOL, atol=ATOL), 'E_REFERENCE', 'Full original score matrix differs')
    return {'status': 'passed', 'observations': len(b), 'rtol': RTOL, 'atol': ATOL,
            'maximum_absolute_score_difference': float(np.max(np.abs(ax-bx))),
            'maximum_absolute_margin_difference': float(np.max(np.abs(av-bv))) if valid.any() else None,
            'reference_sha256': {p.name: sha256(p) for p in reference.glob('*.tsv')},
            'compared': ['ordered IDs', 'native labels', 'status', 'margin and nullness',
                         'score meaning', 'pruned labels', 'full per-label scores']}
