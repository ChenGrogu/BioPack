"""Native Subread 2.0.8 fixed-region counts; no scientific algorithm replacement."""
from pathlib import Path
import subprocess
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.common import require
from biopack.methods import emit
from biopack.atac_region_counts import saf
from biopack.region_design import COUNTING_RULE


def run(request, loaded, output):
    version = subprocess.run(['featureCounts', '-v'], capture_output=True, text=True, check=True)
    require('featureCounts v2.0.8' in version.stdout + version.stderr, 'E_VERSION', 'Frozen featureCounts2.0.8 required')
    regions = loaded['regions']; annotation = output / 'regions.saf'
    saf(regions).to_csv(annotation, sep='\t', index=False)
    native = output / 'native-counts.tsv'
    command = ['featureCounts', '-p', '--countReadPairs', '-M', '--primary', '-O',
               '-Q', '0', '-s', '0', '--minOverlap', '1', '-F', 'SAF',
               '-T', str(request['execution']['cpus']), '-a', str(annotation),
               '-o', str(native), str(loaded['alignment']['path'])]
    with (output / 'logs/featurecounts.log').open('w') as log:
        subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT, cwd='/work')
    table = pd.read_csv(native, sep='\t', comment='#', dtype={'Geneid': str})
    require(table.shape[1] == 7 and list(table.Geneid) == list(regions.region_id), 'E_OUTPUT', 'Native feature order/count columns differ')
    values = pd.to_numeric(table.iloc[:, -1], errors='raise').to_numpy()
    require(np.isfinite(values).all() and (values >= 0).all() and np.equal(values, np.floor(values)).all(), 'E_OUTPUT', 'Invalid native integer counts')
    summary = pd.read_csv(str(native) + '.summary', sep='\t', dtype={'Status': str})
    require(summary.shape[1] == 2 and not summary.Status.duplicated().any(), 'E_OUTPUT', 'Invalid native assignment summary')
    align = request['inputs']['alignment']; reg = request['inputs']['regions']
    obs = pd.DataFrame(dict(sample_id=[align['sample_id']], biological_replicate_id=[align['biological_replicate_id']]), index=[align['sample_id']])
    var = regions.set_index('region_id')[['chrom','start','end']]
    obj = ad.AnnData(X=None, obs=obs, var=var)
    obj.layers['counts'] = sparse.csr_matrix(values.astype('int64').reshape(1, -1))
    obj.uns['biopack'] = dict(modality='atac', scale='raw_counts', unit='fragment', observation_unit='biological_sample',
        semantic_type='bulk_atac_paired_region_counts', normalization='none', counting_rule=COUNTING_RULE,
        multiple_region_policy='count_once_in_each_overlapping_region', source_kind='observed',
        species=reg['species'], assembly=reg['assembly'], region_set_version=reg['region_set_version'],
        coordinates='0-based-half-open', feature_namespace='region_id', feature_version=reg['region_set_version'])
    obj.uns['assignment_summary'] = {str(row.iloc[0]): int(row.iloc[1]) for _, row in summary.iterrows()}
    return emit(obj, output, 'region_counts'), [dict(operation='native_featureCounts', version='2.0.8', command=command,
        coordinate_conversion='SAF Start=BED start+1; End=BED end', counting_rule=COUNTING_RULE,
        multi_mapping_policy='Retain supplied primary alignments including NH>1; no fractional weights',
        additional_filtering='none', tn5_shift='none', assignment_total_is_not_sum_of_overlaps=True)]
