"""Independent original notebook route, with an explicit modern-h5ad input bridge.

Run in the qualified historical container, not the controller. This file is
withheld from adapter generation. No scientific implementation is substituted.
"""
import argparse, json
from pathlib import Path
import h5py
import numpy as np
import pandas as pd
from scipy import sparse
import scanpy as sc
import scanpy_scripts as ss


def strings(dataset):
    return [v.decode('utf8') if isinstance(v, bytes) else str(v) for v in dataset[:]]


def column(frame, name):
    x = frame[name]
    if isinstance(x, h5py.Group):
        categories = strings(x['categories'])
        return [categories[i] for i in x['codes'][:]]
    return strings(x)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True)
    assert sc.__version__ == '1.4.3'
    with h5py.File(str(args.input), 'r') as handle:
        obs = handle['obs']; var = handle['var']; group = handle['layers/counts']
        cells = strings(obs['_index']); genes = strings(var['_index'])
        counts = sparse.csr_matrix((group['data'][:], group['indices'][:], group['indptr'][:]),
                                   shape=tuple(group.attrs['shape']))
        metadata = pd.DataFrame({key: column(obs, key) for key in ('batch', 'CellType', 'sample_id', 'donor_id')}, index=cells)
    assert counts.shape == (len(cells), len(genes)) and len(set(cells)) == len(cells)
    assert np.isfinite(counts.data).all() and (counts.data >= 0).all() and (counts.data == np.floor(counts.data)).all()
    assert np.array_equal(counts.astype(np.float32).data, counts.data), 'Counts exceed exact float32 interchange range'
    # h5ad bridge is identity-preserving: no counts scaling, gene selection or QC here.
    obj = sc.AnnData(counts.astype(np.float32), obs=metadata, var=pd.DataFrame(index=genes))
    np.random.seed(0)
    ss.lib.calculate_qc(obj)
    raw_qc = obj.obs.copy()
    result = ss.lib.simple_default_pipeline(obj, batch='batch',
                filter_kw={'metrics': ['n_counts', 'n_genes', 'percent_ribo', 'percent_top50']})
    raw_qc.to_csv(str(args.output/'native_input_qc.tsv'), sep='\t', index_label='object_id')
    result.obs.to_csv(str(args.output/'native_cells.tsv'), sep='\t', index_label='object_id')
    result.var.to_csv(str(args.output/'native_features.tsv'), sep='\t', index_label='feature_id')
    for name in ('X_pca', 'X_pca_hm', 'X_umap_hm'):
        np.save(str(args.output/(name+'.npy')), result.obsm[name])
    for name in ('connectivities', 'distances'):
        sparse.save_npz(str(args.output/(name+'.npz')), result.uns['neighbors_hm'][name].tocsr())
    summary = []
    for label in sorted(result.obs.CellType.unique()):
        keep = np.asarray(result.obs.CellType == label)
        for gene in ('ACE2', 'TMPRSS2'):
            if gene not in result.raw.var_names:
                summary.append(dict(cell_type=label, gene=gene, cells=int(keep.sum()), status='missing_feature', mean_log_expression=None, fraction_expressing=None))
                continue
            x = result.raw.X[keep, result.raw.var_names.get_loc(gene)]
            summary.append(dict(cell_type=label, gene=gene, cells=int(keep.sum()), status='observed',
                                mean_log_expression=float(x.mean()), fraction_expressing=float((x > 0).mean())))
    pd.DataFrame(summary).to_csv(str(args.output/'native_entry_factor_summary.tsv'), sep='\t', index=False)
    result.write(str(args.output/'native_filtered.h5ad'), compression='gzip')
    report = dict(status='completed_original_call', input_cells=len(cells), input_genes=len(genes),
                  retained_cells=result.n_obs, retained_genes=result.n_vars,
                  entry='scanpy_scripts.lib.simple_default_pipeline',
                  labels='Original GEO assigned_cluster; not regenerated paper manual annotation',
                  representation='Full deposited 20125-gene table differs from the unavailable author 77842-feature input',
                  compatibility='Modern h5ad read via h5py, sparse CSR restored; counts cast float32 for Scanpy1.4.3')
    (args.output/'native_receipt.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report), flush=True)


if __name__ == '__main__':
    main()
