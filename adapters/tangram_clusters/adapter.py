"""Tangram's documented cluster mapping, with explicit gene IDs and CPU mode."""
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.common import require, sha256


def run(request, loaded, output):
    import tangram as tg
    import torch
    torch.set_num_threads(request['execution']['cpus'])
    torch.use_deterministic_algorithms(True)
    ref, rx = loaded['reference']; target, tx = loaded['spatial']
    # Only explicitly required observations and values enter the native method.
    a = ad.AnnData(sparse.csr_matrix(rx), obs=ref.obs[['label']].copy(), var=ref.var.copy())
    b = ad.AnnData(sparse.csr_matrix(tx), obs=target.obs[['sample_id']].copy(), var=target.var.copy())
    genes = list(loaded['training_features'].feature_id)
    tg.pp_adatas(a, b, genes=genes, gene_to_lowercase=False)
    # Source pp_adatas uses a set; canonical ordering is explicit and reproducible.
    a.uns['training_genes'] = b.uns['training_genes'] = sorted(genes)
    p = request['parameters']
    native = tg.map_cells_to_space(a, b, mode='clusters', cluster_label='label', device='cpu',
        num_epochs=p['max_epochs'], learning_rate=p['learning_rate'], scale=True,
        density_prior=p['density_prior'], random_state=request['execution']['seed'], verbose=True)
    require('label' in native.obs, 'E_OUTPUT', 'Native population identities missing')
    labels = list(native.obs.label.astype(str)); require(len(set(labels)) == len(labels), 'E_OUTPUT', 'Duplicate native labels')
    order = sorted(labels); ix = pd.Index(labels).get_indexer(order)
    result = ad.AnnData(np.asarray(native.X)[ix], obs=pd.DataFrame({'n_reference_cells':ref.obs.label.value_counts().reindex(order)}, index=order), var=pd.DataFrame(index=target.obs_names))
    result.uns['biopack'] = dict(semantic_type='population_location_probability', normalization_axis='locations_per_population',
        source_contract_id=request['contract_id'], **{r+'_sha256':request['inputs'][r]['sha256'] for r in request['inputs']})
    result.write_h5ad(output/'mapping.h5ad', compression='gzip')
    native.write_h5ad(output/'native_mapping.h5ad', compression='gzip')
    transforms = [dict(operation='Tangram.pp_adatas', gene_to_lowercase=False, training_feature_order='lexicographic', training_feature_count=len(genes), implicit_log=False),
        dict(operation='Tangram.map_cells_to_space', mode='clusters', cluster_label='label', scale=True, device='cpu', **p),
        dict(operation='native_numpy_array_API_compatibility', repair='dense S allocation: np.array(ndarray) rather than ndarray.toarray()', algorithm_modified=False)]
    return dict(path='mapping.h5ad',format='h5ad',semantic_type='population_location_probability',sha256=sha256(output/'mapping.h5ad')), transforms
