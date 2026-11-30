"""A fixed-region, paired BAM counting profile with explicit mate-overlap units."""
from pathlib import Path
import numpy as np
import pandas as pd
import anndata as ad
from scipy import sparse
from biopack.common import require, resolve, sha256
from biopack.atac_bam import validate_input as validate_bam
from biopack.validation import intervals, matrix
from biopack.region_design import COUNTING_RULE


def validate_input(request, base):
    loaded = validate_bam(request, base)
    descriptor = request['inputs']['regions']; alignment = request['inputs']['alignment']
    for key in ('assembly', 'species'):
        require(descriptor[key] == alignment[key], 'E_ASSEMBLY', 'Regions/BAM ' + key + ' mismatch')
    regions = intervals(descriptor, base)
    require(not regions[['chrom', 'start', 'end']].duplicated().any(), 'E_REGION', 'Duplicate region coordinates')
    require(set(regions.chrom) <= set(alignment['included_chromosomes']), 'E_ASSEMBLY', 'Region outside declared BAM domain')
    sizes = loaded['genome_sizes']['sizes']
    require(all(r.end <= sizes[r.chrom] for r in regions.itertuples()), 'E_COORDINATES', 'Region exceeds chromosome length')
    loaded['regions'] = regions
    return loaded


def saf(regions):
    """BED zero-based half-open to SAF one-based closed, with stable identity."""
    return pd.DataFrame(dict(GeneID=regions.region_id, Chr=regions.chrom,
                             Start=regions.start + 1, End=regions.end, Strand='.'))


def validate_output(request, loaded, output, base):
    path = resolve(base, output['path'])
    require(path.is_relative_to(Path(base).resolve()) and path.is_file(), 'E_OUTPUT', 'Output outside result directory or missing')
    require(sha256(path) == output['sha256'], 'E_OUTPUT', 'Count output changed')
    obj = ad.read_h5ad(path); descriptor = dict(obj.uns.get('biopack', {}))
    expected = dict(modality='atac', scale='raw_counts', unit='fragment',
                    observation_unit='biological_sample', semantic_type='bulk_atac_paired_region_counts',
                    normalization='none', counting_rule=COUNTING_RULE,
                    multiple_region_policy='count_once_in_each_overlapping_region', source_kind='observed')
    regions = request['inputs']['regions']; alignment = request['inputs']['alignment']
    expected.update({key: regions[key] for key in ('assembly', 'species', 'region_set_version')})
    expected.update(coordinates='0-based-half-open', feature_namespace='region_id', feature_version=regions['region_set_version'])
    require(all(descriptor.get(k) == v for k, v in expected.items()), 'E_OUTPUT', 'Count semantics do not match declared overlap event')
    descriptor.update(path=str(path), layer='counts')
    checked, x = matrix(descriptor, base)
    require(list(checked.obs_names) == [alignment['sample_id']] and list(checked.var_names) == list(loaded['regions'].region_id),
            'E_OUTPUT', 'Sample/region order or identity changed')
    require('biological_replicate_id' in checked.obs and list(checked.obs.biological_replicate_id) == [alignment['biological_replicate_id']],
            'E_OUTPUT', 'Biological replicate identity changed')
    for column in ('chrom', 'start', 'end'):
        require(list(checked.var[column]) == list(loaded['regions'][column]), 'E_OUTPUT', 'Output region coordinates changed')
    values = x.data if sparse.issparse(x) else np.asarray(x)
    require(np.equal(values, np.floor(values)).all() and (values >= 0).all(), 'E_OUTPUT', 'Noninteger fragment counts')
    summary = checked.uns.get('assignment_summary', {})
    require('Assigned' in summary and all(isinstance(v, (int, np.integer)) and v >= 0 for v in summary.values()),
            'E_OUTPUT', 'Native nonnegative assignment summary is required')
    # With -O a fragment may contribute to multiple regions; these sums need not be equal.
    return True
