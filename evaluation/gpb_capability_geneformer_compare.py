"""Geneformer identity and embedding comparison, frozen before adapter generation."""
from pathlib import Path
import json
import anndata as ad
import numpy as np


def compare(output, reference, request, assets):
    output, reference, request = Path(output), Path(reference), Path(request)
    req = json.loads(request.read_text())
    source = ad.read_h5ad(request.parent / req['inputs']['matrix']['path'])
    actual = ad.read_h5ad(output / 'embedding.h5ad')
    native = np.load(reference / 'embedding.npy', allow_pickle=False)
    assert list(actual.obs_names) == json.loads((reference / 'ids.json').read_text()) == list(source.obs_names)
    x = np.asarray(actual.X)
    assert x.shape == native.shape == (source.n_obs, 256)
    assert np.isfinite(x).all() and np.allclose(x, native, rtol=1e-4, atol=1e-5)
    expected = json.loads((reference / 'feature-audit.json').read_text())
    audit = actual.uns['input_feature_used']
    assert list(audit.feature_id) == [r['feature_id'] for r in expected]
    assert list(audit.used.astype(bool)) == [r['used'] for r in expected]
    assert list(audit.mapped_id.fillna('').astype(str)) == [r['mapped_id'] for r in expected]
    receipt = json.loads((reference / 'receipt.json').read_text())
    mapping = {'checkpoint': 'Geneformer-V1-10M/model.safetensors',
               'configuration': 'Geneformer-V1-10M/config.json',
               'vocabulary': 'gene_dictionaries_30m/token_dictionary_gc30M.pkl',
               'gene_medians': 'gene_dictionaries_30m/gene_median_dictionary_gc30M.pkl',
               'gene_names': 'gene_dictionaries_30m/gene_name_id_dict_gc30M.pkl',
               'gene_aliases': 'gene_dictionaries_30m/ensembl_mapping_dict_gc30M.pkl'}
    for key, filename in mapping.items():
        assert actual.uns['biopack']['asset_sha256'][key] == receipt['assets'][filename]
    return dict(status='passed', cells=source.n_obs, dimensions=256,
                max_absolute_error=float(np.max(np.abs(x-native))), rtol=1e-4, atol=1e-5,
                used_genes=sum(r['used'] for r in expected), biological_accuracy='not_assessed')
