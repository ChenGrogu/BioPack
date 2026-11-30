"""Reference-population mapping: probabilities over locations, not compositions."""
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.common import require, resolve, sha256
from biopack.validation import matrix, table, ids


def validate_input(request, base):
    loaded = {}
    for role, d in request['inputs'].items():
        p = resolve(base, d['path'])
        require(p.is_file(), 'E_INPUT_MISSING', role)
        require(sha256(p) == d['sha256'], 'E_CHECKSUM', role)
        if role in ('reference', 'spatial'):
            a, x = matrix(d, base)
            require(np.all(np.asarray(x.sum(axis=1)).ravel() > 0), 'E_EMPTY', 'Zero library')
            require(a.obs.sample_id.astype(str).str.strip().ne('').all(), 'E_ID', 'Empty sample')
            loaded[role] = (a, x)
    ref, rx = loaded['reference']; target, tx = loaded['spatial']
    for k in ('species', 'feature_namespace', 'feature_version', 'unit', 'scale'):
        require(request['inputs']['reference'][k] == request['inputs']['spatial'][k], 'E_SEMANTICS', k)
    require('label' in ref.obs and ref.obs.label.notna().all() and ref.obs.label.map(lambda v:isinstance(v,str) and bool(v.strip())).all(), 'E_LABELS', 'Reference population labels required')
    require({'x','y'} <= set(target.obs), 'E_COORDINATES', 'Spatial coordinates required')
    xy = target.obs[['x','y']].apply(pd.to_numeric, errors='coerce').to_numpy()
    require(np.isfinite(xy).all(), 'E_COORDINATES', 'Finite coordinates required')
    for k in ('coordinate_units', 'coordinate_frame'):
        require(target.uns['biopack'].get(k) == request['inputs']['spatial'][k], 'E_COORDINATES', k)
    d = request['inputs']['training_features']
    require(d['species'] == request['inputs']['reference']['species'] and d['feature_namespace'] == request['inputs']['reference']['feature_namespace'], 'E_FEATURES', 'Marker species/namespace mismatch')
    genes = table(resolve(base, d['path']), ['feature_id']); ids(genes.feature_id, 'training features')
    for a, x in ((ref, rx), (target, tx)):
        idx = a.var_names.get_indexer(genes.feature_id)
        require((idx >= 0).all(), 'E_FEATURES', 'Training features absent from an input')
        require(np.all(np.asarray(x[:, idx].sum(axis=0)).ravel() > 0), 'E_FEATURES', 'Zero training feature')
    loaded['training_features'] = genes
    return loaded


def validate_output(request, loaded, output, base):
    p = resolve(base, output['path'])
    require(p.is_relative_to(Path(base).resolve()) and p.is_file(), 'E_OUTPUT', 'Missing local output')
    require(sha256(p) == output['sha256'], 'E_OUTPUT', 'Changed output')
    a = ad.read_h5ad(p); ref = loaded['reference'][0]; target = loaded['spatial'][0]
    labels = sorted(set(ref.obs.label))
    require(list(a.obs_names) == labels and a.var_names.equals(target.obs_names), 'E_OUTPUT', 'Mapping identities/order differ')
    require('n_reference_cells' in a.obs and np.array_equal(a.obs.n_reference_cells.to_numpy(), ref.obs.label.value_counts().reindex(labels).to_numpy()), 'E_OUTPUT', 'Reference population sizes differ')
    x = a.X; v = x.data if sparse.issparse(x) else np.asarray(x)
    require(np.isfinite(v).all() and (v >= 0).all() and (v <= 1).all(), 'E_OUTPUT', 'Invalid probabilities')
    require(np.allclose(np.asarray(x.sum(axis=1)).ravel(), 1, rtol=0, atol=1e-5), 'E_OUTPUT', 'Each population must sum to one over all locations')
    meta = a.uns.get('biopack', {})
    require(meta.get('semantic_type') == 'population_location_probability' and meta.get('normalization_axis') == 'locations_per_population', 'E_OUTPUT', 'Do not label this output as cell composition')
    require(meta.get('source_contract_id') == request['contract_id'], 'E_OUTPUT', 'Interface mismatch')
    for role in ('reference','spatial','training_features'):
        require(meta.get(role+'_sha256') == request['inputs'][role]['sha256'], 'E_OUTPUT', 'Missing input provenance')
    return True
