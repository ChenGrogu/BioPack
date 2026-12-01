"""Lossless complete GEO bulk table conversion; execute inside a container."""
import argparse, hashlib, json, re
from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse


def digest(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True)
    counts_path = args.source/'GSE290979_count_matrix.txt.gz'
    soft_path = args.source/'GSE290979.family.soft.txt'
    counts = pd.read_csv(counts_path, sep=r'\s+', index_col=0)
    assert counts.index.is_unique and counts.columns.is_unique
    values = counts.to_numpy()
    assert np.isfinite(values).all() and (values >= 0).all() and (values == np.floor(values)).all()
    rows = []
    for block in soft_path.read_text().split('^SAMPLE = ')[1:]:
        lines = block.splitlines()
        row = {'geo_accession': lines[0].strip()}
        for line in lines:
            if line.startswith('!Sample_characteristics_ch1 = '):
                key, value = line.split(' = ', 1)[1].split(': ', 1)
                row[key.replace(' ', '_')] = value
            elif line.startswith('!Sample_description = BULK-SAM-'):
                assert 'sample_id' not in row
                row['sample_id'] = line.split(' = ', 1)[1].strip()
            elif line.startswith('!Sample_title = '):
                row['title'] = line.split(' = ', 1)[1]
        rows.append(row)
    obs = pd.DataFrame(rows).set_index('sample_id', drop=False)
    assert obs.index.is_unique and set(obs.index) == set(counts.columns)
    obs = obs.loc[counts.columns].copy()
    assert len(obs) == 31 and obs.cell_line.nunique() == 5
    assert obs[['cell_line', 'genotype', 'treatment']].notna().all().all()
    obs['biological_unit'] = 'organoid_culture'
    obs['donor_id'] = obs.cell_line  # Preserve repeated line identity, never invent 31 donors.
    obs['replicate'] = obs.title.str.extract(r'replicate (\d+)', expand=False)
    assert obs.replicate.notna().all()
    assert not obs.duplicated(['cell_line', 'treatment', 'replicate']).any()
    obj = ad.AnnData(X=None, obs=obs, var=pd.DataFrame(index=counts.index.astype(str)))
    obj.layers['counts'] = sparse.csr_matrix(values.T.astype(np.int64))
    meta = dict(modality='rna', scale='raw_counts', unit='read', observation_unit='biological_sample',
                species='Homo sapiens', feature_namespace='gene_symbol',
                feature_version='GSE290979_deposited_gene_counts', normalization='none')
    obj.uns['biopack'] = meta
    obj.uns['replication_note'] = '31 distinct organoid cultures from 5 repeated cell lines; cell-line identities retained. No assertion of 31 independent donors.'
    obj.write_h5ad(args.output/'counts.h5ad', compression='gzip')
    obs.to_csv(args.output/'samples.tsv', sep='\t', index=False)
    descriptor = dict(meta, path='counts.h5ad', format='h5ad', semantic_type='bulk_rna_observed_counts',
                      axis='observations_by_features', layer='counts', sha256=digest(args.output/'counts.h5ad'))
    groups = obs.groupby(['cell_line', 'genotype', 'treatment']).size().reset_index(name='cultures')
    report = dict(status='format_conversion_only', descriptor=descriptor, shape=list(obj.shape),
                  sources=[dict(path=str(p.name), sha256=digest(p)) for p in [counts_path, soft_path]],
                  groups=groups.to_dict('records'),
                  conversion='Every deposited gene and all 31 columns preserved as integer counts; sample mapping from explicit GEO Sample_description, never positional matching.',
                  limitations=['Paper does not publish a complete executable design or dependency lock.',
                               'STAR output is labelled read counts from paper/GEO provenance; no reinterpretation as measured molecule counts.',
                               'Replicate numbers are culture metadata, not confirmed paired measurements across treatments.'])
    (args.output/'preparation.json').write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps({'shape': report['shape'], 'groups': report['groups']}), flush=True)


if __name__ == '__main__':
    main()
