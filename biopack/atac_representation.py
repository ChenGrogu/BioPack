"""Content checks for the insertion-count ATAC embedding interface.

Counting provenance is a producer declaration, not an inference from integers.
This module does not reconstruct BAM/fragments or certify upstream biology.
"""
import hashlib
import json
from pathlib import Path

import anndata as ad
import numpy as np
from scipy import sparse

from biopack.common import require, resolve, sha256
from biopack.validation import matrix


def region_digest(assembly, var):
    rows = [[str(i), str(r.chrom), int(r.start), int(r.end)] for i, r in var.iterrows()]
    payload = json.dumps({'assembly': assembly, 'coordinates': '0-based-half-open', 'regions': rows},
                         ensure_ascii=False, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()


def validate_input(request, base):
    d = request['inputs']['matrix']
    path = resolve(base, d['path'])
    require(path.is_file(), 'E_INPUT_MISSING', 'Matrix does not exist')
    require(sha256(path) == d['sha256'], 'E_CHECKSUM', 'Matrix checksum mismatch')
    a, x = matrix(d, base)
    meta = a.uns['biopack']
    for key in ('semantic_type', 'axis', 'chromosome_style', 'region_set_sha256',
                'source_sha256', 'counting_rule', 'producer', 'producer_version', 'evidence_kind'):
        require(str(meta.get(key, '')) == str(d[key]), 'E_SEMANTICS', f'File/request mismatch: {key}')
    require(a.obs.sample_id.astype(str).str.strip().ne('').all(), 'E_ID', 'Empty sample identity')
    require('region_id' in a.var and list(a.var.region_id) == list(a.var_names),
            'E_REGION', 'var.region_id must match feature IDs in order')
    for key in ('start', 'end'):
        values = np.asarray(a.var[key])
        require(np.issubdtype(values.dtype, np.number) and np.isfinite(values).all()
                and (values == np.floor(values)).all(), 'E_COORDINATES', 'Noninteger coordinates')
    chrom = a.var.chrom.astype(str)
    require(chrom.str.strip().ne('').all(), 'E_COORDINATES', 'Empty chromosome')
    prefixed = chrom.str.startswith('chr')
    require(prefixed.all() if d['chromosome_style'] == 'chr' else (~prefixed).all(),
            'E_ASSEMBLY', 'Chromosome naming differs from declared reference')
    expected = [f"{d['assembly']}:{r.chrom}:{int(r.start)}-{int(r.end)}" for _, r in a.var.iterrows()]
    require(list(a.var_names) == expected, 'E_REGION', 'Canonical region IDs do not agree with assembly/coordinates')
    require(region_digest(d['assembly'], a.var) == d['region_set_sha256'], 'E_REGION', 'Region-set identity changed')
    require((np.asarray(x.sum(axis=1)).ravel() > 0).all(), 'E_ZERO_LIBRARY', 'Zero-count cells are excluded by this profile')
    require((np.asarray(x.sum(axis=0)).ravel() > 0).all(), 'E_ZERO_FEATURE', 'Zero-count regions require explicit preprocessing')
    require(request['parameters']['n_components'] < min(a.shape) - 1,
            'E_PARAMETER', 'n_components must be smaller than both dimensions minus one')
    return {'matrix': (a, x)}


def validate_output(request, loaded, output, base):
    path = resolve(base, output['path'])
    require(path.is_relative_to(Path(base).resolve()) and path.is_file(), 'E_OUTPUT', 'Core output must exist within result folder')
    require(sha256(path) == output['sha256'], 'E_OUTPUT', 'Output hash differs')
    a = loaded['matrix'][0]
    result = ad.read_h5ad(path)
    k = request['parameters']['n_components']
    require(result.shape == (a.n_obs, k), 'E_OUTPUT', 'Embedding shape differs from requested dimensions')
    require(result.obs_names.equals(a.obs_names), 'E_OUTPUT', 'Cell identity/order changed')
    require('sample_id' in result.obs and result.obs.sample_id.astype(str).equals(a.obs.sample_id.astype(str)),
            'E_OUTPUT', 'Sample identity changed')
    require(list(result.var_names) == [f'dimension_{i+1}' for i in range(k)], 'E_OUTPUT', 'Invalid dimension IDs')
    x = result.X
    require(x is not None, 'E_OUTPUT', 'Missing embedding')
    values = x.data if sparse.issparse(x) else np.asarray(x)
    require(np.isfinite(values).all(), 'E_OUTPUT', 'Nonfinite embedding')
    require(np.any(values != 0), 'E_OUTPUT', 'All-zero embedding')
    expected = {'semantic_type': 'embedding', 'modality': 'atac', 'scale': 'embedding',
                'unit': 'latent_coordinate', 'source_contract_id': request['contract_id'],
                'source_matrix_sha256': request['inputs']['matrix']['sha256'],
                'source_region_set_sha256': request['inputs']['matrix']['region_set_sha256']}
    meta = result.uns.get('biopack', {})
    require(all(str(meta.get(k, '')) == v for k, v in expected.items()), 'E_OUTPUT', 'Embedding meaning/source mismatch')
    require(isinstance(meta.get('method'), str) and bool(meta['method']), 'E_OUTPUT', 'Missing embedding method')
    return result
