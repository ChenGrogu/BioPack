"""Independent original-method script. Execute only in the native container."""
from pathlib import Path
import hashlib
import importlib.metadata as md
import json
import random
import sys
import time
import numpy as np
import pandas as pd
import anndata as ad
import scanpy as sc
import pySingleCellNet as pyscn


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def main():
    request_path, output = map(Path, sys.argv[1:])
    request = json.loads(request_path.read_text())
    output.mkdir(parents=True, exist_ok=True)
    loaded = {}
    for role, desc in request['inputs'].items():
        path = request_path.parent / desc['path']
        assert digest(path) == desc['sha256']
        assert desc['scale'] == 'log1p_normalized' and desc['semantic_type'] == 'rna_log_matrix'
        a = ad.read_h5ad(path)
        if desc['layer'] != 'X': a.X = a.layers[desc['layer']].copy()
        loaded[role] = a
    reference, query = loaded['reference'], loaded['query']
    assert reference.var_names.equals(query.var_names)
    assert reference.obs_names.is_unique and query.obs_names.is_unique
    assert reference.n_obs * reference.n_vars < 250_000_000
    assert reference.obs['label'].notna().all()
    reference.obs['label'] = reference.obs['label'].astype('category').cat.remove_unused_categories()
    assert 'rand' not in reference.obs['label'].cat.categories
    seed = request['execution']['seed']; random.seed(seed); np.random.seed(seed)
    sc.settings.n_jobs = 1
    # Original public workflow expects already normalized data and reference HVGs.
    # No normalization/logging, query fitting, cell subsampling or truth labels.
    sc.pp.highly_variable_genes(reference, flavor='seurat', n_top_genes=2000, subset=False)
    assert reference.var.highly_variable.sum() > 50
    tick = time.monotonic()
    classifier = pyscn.tl.train_classifier(reference, groupby='label', n_rand=None,
        n_top_genes=30, n_top_gene_pairs=40, n_trees=1000, prop_other=0.5,
        layer=None, n_comps=50, build_graph=False, random_state=seed)
    train_seconds = time.monotonic() - tick
    pyscn.tl.classify_anndata(query, classifier, nrand=0, min_gene_overlap=1.0)
    scores = query.obsm['SCN_score']
    labels = query.obs['SCN_class_argmax'].astype(str)
    assert scores.index.equals(query.obs_names) and len(scores) == query.n_obs
    assert set(labels) <= set(reference.obs['label'].astype(str)) | {'rand'}
    assert np.isfinite(scores.to_numpy()).all() and ((scores >= 0) & (scores <= 1)).all().all()
    np.testing.assert_allclose(scores.sum(axis=1), 1.0, rtol=0, atol=1e-10)
    assert np.array_equal(labels.to_numpy(), scores.idxmax(axis=1).to_numpy())
    pd.DataFrame({'object_id':query.obs_names, 'native_label':labels.to_numpy(),
        'max_probability':scores.max(axis=1).to_numpy(), 'random_profile_probability':scores['rand'].to_numpy()}).to_csv(output/'reference.tsv',sep='\t',index=False)
    scores.to_csv(output/'native-probabilities.tsv',sep='\t',index=True)
    pd.DataFrame(classifier['topPairGenes'],columns=['gene_1','gene_2']).to_csv(output/'native-gene-pairs.tsv',sep='\t',index=False)
    pd.DataFrame({'feature_id':reference.var_names,'selected':reference.var.highly_variable.to_numpy()}).to_csv(output/'reference-hvg.tsv',sep='\t',index=False)
    receipt = dict(status='passed_native_qualification', method='PySingleCellNet',version=md.version('pySingleCellNet'),
        request_sha256=digest(request_path), inputs={role:request['inputs'][role]['sha256'] for role in loaded},
        reference_cells=reference.n_obs, query_cells=query.n_obs, input_genes=query.n_vars,
        hvg=int(reference.var.highly_variable.sum()), gene_pairs=len(classifier['topPairGenes']),
        random_class_predictions=int((labels=='rand').sum()), training_seconds=train_seconds,
        source_script_sha256=digest(__file__),reference_sha256=digest(output/'reference.tsv'),
        preprocessing='reference-only seurat HVG2000; provided measured ln1p values unchanged',
        native_parameters=dict(n_top_genes=30,n_top_gene_pairs=40,n_trees=1000,n_rand=None,
            n_comps=50,build_graph=False,random_state=seed,query_nrand=0,min_gene_overlap=1.0),
        score_kind='native random-forest class probability including the randomized-profile class',
        adapter_written=False, automatic_onboarding='not_run', independent_adapter_comparison='not_run')
    (output/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps(receipt),flush=True)


if __name__=='__main__':main()
