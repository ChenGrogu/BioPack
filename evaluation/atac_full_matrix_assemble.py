"""Container-only assembly of complete measured count matrices, no model fit.

The two prospective views are all selected nuclear regions and all autosomal
regions. They share four cultures and are not independent biological cohorts.
"""
import argparse
import hashlib
import json
from pathlib import Path

import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse


def digest(path):
    h = hashlib.sha256()
    with Path(path).open('rb') as f:
        while b := f.read(1024**2):
            h.update(b)
    return h.hexdigest()


def main(manifest, output):
    doc = json.loads(manifest.read_text()); objects = []; samples = []
    for row in doc['samples']:
        path = Path(row['container_path'])
        assert digest(path) == row['sha256']
        obj = ad.read_h5ad(path)
        assert obj.n_obs == 1 and obj.obs_names[0] == row['metadata']['sample_id']
        assert obj.uns['biopack']['unit'] == 'fragment'
        assert obj.uns['biopack']['counting_rule'] == 'one_fragment_per_region_if_any_aligned_mate_overlaps'
        if objects:
            assert obj.var.equals(objects[0].var)
            assert obj.uns['biopack'] == objects[0].uns['biopack']
        objects.append(obj); samples.append(row['metadata'])
    assert len(objects) == 4
    obs = pd.DataFrame(samples).set_index('sample_id', drop=False)
    assert obs.index.is_unique and obs.source_unit_id.is_unique
    assert obs.groupby('condition').size().to_dict() == {'GM12878': 2, 'K562': 2}
    counts = sparse.vstack([o.layers['counts'] for o in objects], format='csr')
    assert np.isfinite(counts.data).all() and (counts.data >= 0).all()
    assert np.equal(counts.data, np.floor(counts.data)).all()
    full = ad.AnnData(X=None, obs=obs, var=objects[0].var.copy())
    full.layers['counts'] = counts
    full.uns['biopack'] = dict(objects[0].uns['biopack'])
    result = dict(status='passed', scientific_fit=False, cohorts=1, biological_cultures=4,
                  views=[], manifest_sha256=digest(manifest), script_sha256=digest(__file__),
                  selection='All complete primary-nuclear union regions and their complete autosomal view; no random subset, no effect/p-value selection')
    for name, mask in [('all_nuclear', np.ones(full.n_vars, dtype=bool)),
                       ('all_autosomes', full.var.chrom.isin(['chr'+str(n) for n in range(1, 23)]).to_numpy())]:
        obj = full[:, mask].copy()
        assert obj.n_vars > 0
        version = 'sha256:' + hashlib.sha256(('\n'.join(obj.var_names)+'\n').encode()).hexdigest()
        obj.uns['biopack'].update(region_set_version=version, feature_version=version)
        obj.uns['region_selection'] = dict(view=name, parent_region_set=full.uns['biopack']['region_set_version'],
                                         source='Complete four-sample MACS3 overlap-only peak union', outcome_used=False)
        dest = output/name; dest.mkdir()
        obj.write_h5ad(dest/'counts.h5ad', compression='gzip')
        obj.obs.to_csv(dest/'samples.tsv', sep='\t', index=False)
        obj.var.to_csv(dest/'regions.tsv', sep='\t', index_label='region_id')
        desc = dict(obj.uns['biopack'])
        desc.update(path='counts.h5ad', sha256=digest(dest/'counts.h5ad'), format='h5ad',
                    axis='observations_by_features', layer='counts')
        request = dict(protocol_version='1.0.0', contract_id='differential_accessibility/biological_region_counts@1.0.0',
                       inputs=dict(matrix=desc),
                       parameters=dict(contrast=dict(column='condition', numerator='K562', denominator='GM12878'),
                                       alpha=0.05, categorical_covariates=[]),
                       execution=dict(cpus=2, memory_mb=8192, timeout_seconds=7200, seed=17, network=False))
        (dest/'request.json').write_text(json.dumps(request, indent=2)+'\n')
        result['views'].append(dict(dataset=name, samples=obj.n_obs, regions=obj.n_vars,
                                   total_count_events=int(counts[:, mask].sum()),
                                   request_sha256=digest(dest/'request.json'), input_sha256=desc['sha256']))
    assert result['views'][0]['input_sha256'] != result['views'][1]['input_sha256']
    (output/'receipt.json').write_text(json.dumps(result, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('manifest', type=Path); parser.add_argument('output', type=Path)
    args = parser.parse_args(); main(args.manifest, args.output)
