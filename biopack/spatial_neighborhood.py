"""Reviewed coordinate/label checks; the original spatial method runs in its adapter."""
from pathlib import Path
import itertools
import anndata as ad
import numpy as np
import pandas as pd
from biopack.common import require, resolve, sha256


def validate_inputs(request, base):
    d = request['inputs']['locations']
    path = resolve(base, d['path'])
    require(path.is_file(), 'E_INPUT_MISSING', 'Spatial locations absent')
    require(sha256(path) == d['sha256'], 'E_CHECKSUM', 'Spatial locations changed')
    a = ad.read_h5ad(path)
    from biopack.validation import ids
    ids(a.obs_names, 'spatial location IDs')
    require(a.n_obs >= 3 and list(a.var_names) == ['x', 'y'], 'E_COORDINATES', 'Ordered x/y coordinate axes required')
    x = np.asarray(a.X)
    require(x.shape == (a.n_obs, 2) and np.isfinite(x).all() and (x >= 0).all(), 'E_COORDINATES', 'Invalid full-resolution image pixel coordinates')
    require(len(np.unique(x, axis=0)) == a.n_obs, 'E_COORDINATES', 'Coincident spatial locations require a different profile')
    meta = a.uns.get('biopack', {})
    for key in ('semantic_type', 'modality', 'scale', 'observation_unit', 'unit', 'axis', 'coordinate_system', 'species', 'source_id', 'label_source'):
        require(meta.get(key) == d[key], 'E_SEMANTICS', 'Spatial metadata mismatch: ' + key)
    require('sample_id' in a.obs and a.obs.sample_id.notna().all() and a.obs.sample_id.astype(str).str.strip().ne('').all(), 'E_METADATA', 'Sample identity required')
    require(a.obs.sample_id.nunique() == 1, 'E_SAMPLE', 'Single-section profile rejects cross-sample neighbors')
    key = request['parameters']['cluster_key']
    require(key in a.obs and a.obs[key].notna().all(), 'E_LABELS', 'Provided spatial labels required')
    labels = a.obs[key].astype(str)
    require(labels.str.strip().ne('').all() and labels.nunique() >= 2, 'E_LABELS', 'At least two nonempty labels required')
    require(request['parameters']['n_neighbors'] < a.n_obs, 'E_PARAMETER', 'More neighbors than locations')
    return {'locations': (a, x)}


def validate_output(request, loaded, output, base):
    path = resolve(base, output['path'])
    require(path.is_relative_to(Path(base).resolve()) and path.is_file(), 'E_OUTPUT', 'Output missing or outside job')
    require(sha256(path) == output['sha256'], 'E_OUTPUT', 'Output checksum differs')
    frame = pd.read_csv(path, sep='\t', dtype=str, keep_default_na=False)
    require(list(frame) == ['source_label', 'target_label', 'count', 'zscore', 'test_status'], 'E_OUTPUT', 'Spatial enrichment fields/order differ')
    a = loaded['locations'][0]
    labels = sorted(a.obs[request['parameters']['cluster_key']].astype(str).unique())
    require(list(zip(frame.source_label, frame.target_label)) == list(itertools.product(labels, repeat=2)), 'E_OUTPUT', 'Missing, duplicate or reordered label pairs')
    try:
        counts = frame['count'].astype(float).to_numpy()
    except ValueError:
        require(False, 'E_OUTPUT', 'Nonnumeric edge count')
    require(np.isfinite(counts).all() and (counts >= 0).all() and np.equal(counts, np.floor(counts)).all(), 'E_OUTPUT', 'Invalid directed adjacency counts')
    for row in frame.itertuples():
        require(row.test_status in ('tested', 'zero_null_variance'), 'E_OUTPUT', 'Unknown enrichment test status')
        if row.test_status == 'zero_null_variance':
            require(row.zscore == '', 'E_OUTPUT', 'Undefined standardized score must be null')
        else:
            try:
                score = float(row.zscore)
            except ValueError:
                require(False, 'E_OUTPUT', 'Missing/nonnumeric enrichment score')
            require(np.isfinite(score), 'E_OUTPUT', 'Nonfinite standardized enrichment')
    n = len(labels)
    c = counts.reshape(n, n)
    require(np.array_equal(c, c.T), 'E_OUTPUT', 'Undirected spatial graph must give symmetric directed pair counts')
    return True
