"""Independent input/design checks and direct original edgeR call for the paper case."""
import argparse, json, subprocess
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.io import mmwrite


def validate_design(obs, parameters):
    block, condition = parameters['block_column'], parameters['condition_column']
    reference, target = parameters['reference'], parameters['target']
    if reference == target:
        raise ValueError('Contrast requires distinct conditions')
    if not obs.index.is_unique or (obs.index.astype(str).str.strip() == '').any():
        raise ValueError('Unique nonempty sample IDs required')
    if not {block, condition, 'biological_unit'} <= set(obs.columns):
        raise ValueError('Missing explicit sample, blocking or biological-unit metadata')
    if obs[[block, condition, 'biological_unit']].isna().any().any():
        raise ValueError('Missing metadata values')
    if not obs.biological_unit.eq('organoid_culture').all():
        raise ValueError('Selected analysis is conditional on observed organoid cultures')
    selected = obs.loc[obs[condition].isin([reference, target])].copy()
    if set(selected[condition]) != {reference, target} or selected[block].nunique() < 2:
        raise ValueError('Both conditions and at least two independent line blocks required')
    table = pd.crosstab(selected[block], selected[condition]).reindex(columns=[reference, target], fill_value=0)
    if (table < 2).any().any():
        raise ValueError('Each block needs at least two cultures in both conditions; confounding is rejected')
    dummies = pd.get_dummies(selected[block].astype(str), drop_first=True).to_numpy(dtype=float)
    design = np.column_stack([np.ones(len(selected)), dummies, (selected[condition] == target).astype(float)])
    rank = np.linalg.matrix_rank(design)
    if rank != design.shape[1] or len(selected) <= rank:
        raise ValueError('Non-estimable contrast or no residual degrees of freedom')
    return selected, dict(samples=len(selected), blocks=len(table), design_rank=int(rank),
                          residual_df=int(len(selected)-rank), counts=table.to_dict(),
                          inference='Treatment association conditional on the observed cell-line blocks; not a population-donor effect')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--request', type=Path, required=True)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(); args.output.mkdir(exist_ok=True)
    request = json.loads(args.request.read_text()); parameters = request['parameters']
    obj = ad.read_h5ad(args.input); counts = obj.layers[request['inputs']['matrix']['layer']]
    values = counts.data if sparse.issparse(counts) else np.asarray(counts).ravel()
    assert obj.var_names.is_unique and np.isfinite(values).all() and (values >= 0).all() and (values == np.floor(values)).all()
    assert (np.asarray(counts.sum(axis=1)).ravel() > 0).all()
    _, design = validate_design(obj.obs, parameters)
    (args.output/'design-check.json').write_text(json.dumps(design, indent=2)+'\n')
    mmwrite(str(args.output/'counts.mtx'), sparse.coo_matrix(counts.T))
    obj.obs.to_csv(args.output/'samples.tsv', sep='\t', index_label='object_id')
    (args.output/'genes.txt').write_text('\n'.join(obj.var_names)+'\n')
    (args.output/'parameters.json').write_text(json.dumps(parameters))
    subprocess.run(['Rscript', '--vanilla', '/reference.R', str(args.output)], check=True)


if __name__ == '__main__':
    main()
