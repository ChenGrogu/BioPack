"""Independent biological culture/subject designs for measured ATAC counts.

This separate profile does not relax the frozen independent-donor RNA profile.
Identity consistency is checked; biological independence remains source evidence
or an explicit user declaration, never something inferred from unique strings.
"""
import numpy as np
from biopack.common import require, resolve, sha256
from biopack.validation import matrix, ids
from biopack.bulk_design import design_matrix, validate_output

COUNTING_RULE = 'one_fragment_per_region_if_any_aligned_mate_overlaps'
REPLICATE_TYPES = {'independent_biological_culture', 'independent_subject'}


def validate(request, base):
    desc = request['inputs']['matrix']
    path = resolve(base, desc['path'])
    require(path.is_file(), 'E_INPUT_MISSING', 'ATAC count matrix missing')
    require(sha256(path) == desc['sha256'], 'E_CHECKSUM', 'ATAC matrix changed')
    obj, x = matrix(desc, base)
    obs, var = obj.obs, obj.var
    meta = obj.uns.get('biopack', {})
    for field in ('semantic_type', 'counting_rule', 'multiple_region_policy', 'source_kind'):
        require(meta.get(field) == desc[field], 'E_SEMANTICS', 'File/request mismatch: ' + field)
    identity_fields = {'sample_id', 'biological_replicate_id', 'source_unit_id',
                'replicate_type', 'condition', 'source_accession',
                'source_evidence_status', 'source_evidence_version'}
    params = request['parameters']; covs = params['categorical_covariates']
    required = identity_fields | set(covs)
    require(required <= set(obs), 'E_DESIGN', 'Biological units and source evidence must be explicit')
    for name in required:
        require(obs[name].notna().all() and all(isinstance(v, str) and bool(v.strip()) for v in obs[name]),
                'E_DESIGN', 'Missing/non-string identity or categorical design value: ' + name)
    for name in ('sample_id', 'biological_replicate_id', 'source_unit_id'):
        ids(obs[name], name)
    require(list(obs.sample_id) == list(obj.obs_names), 'E_ID', 'Sample identity/order differs')
    types = set(obs.replicate_type)
    require(len(types) == 1 and types <= REPLICATE_TYPES, 'E_REPLICATES', 'One declared independent biological unit type is required')
    require(set(obs.source_evidence_status) <= {'producer_metadata', 'user_declared'},
            'E_REPLICATES', 'Evidence must not claim program-proven biological independence')
    if types == {'independent_subject'}:
        require('donor_id' in obs and obs.donor_id.notna().all(), 'E_REPLICATES', 'Independent subjects require donor identity')
        ids(obs.donor_id, 'independent donor IDs')
    for name in ('start', 'end'):
        values = np.asarray(var[name])
        require(np.issubdtype(values.dtype, np.number) and np.isfinite(values).all() and np.equal(values, np.floor(values)).all(),
                'E_COORDINATES', 'Region coordinates must be finite integers')
    require(all(isinstance(v, str) and bool(v.strip()) for v in var.chrom), 'E_COORDINATES', 'Missing chromosome identity')
    # matrix() also rejects duplicate coordinates, negative starts and empty intervals.
    contrast = params['contrast']; a, b = contrast['numerator'], contrast['denominator']
    require(a != b and {a, b} <= set(obs.condition), 'E_CONTRAST', 'Two distinct observed contrast levels are required')
    require(obs.groupby('condition', observed=True).size().min() >= 2, 'E_REPLICATES', 'At least two biological units per modeled condition')
    require(not set(covs) & (identity_fields | {'donor_id'}), 'E_DESIGN', 'Identity/evidence/condition is not a nuisance covariate')
    require('batch' not in obs or obs.batch.nunique() == 1 or 'batch' in covs, 'E_DESIGN', 'A varying recorded batch must be modeled')
    require(all(obs[c].nunique() > 1 for c in covs), 'E_DESIGN', 'Constant nuisance covariate')
    design, vector, encoding = design_matrix(obs, params)
    require(len(obs) > design.shape[1] and np.linalg.matrix_rank(design.to_numpy()) == design.shape[1],
            'E_DESIGN', 'Confounded or saturated additive design')
    require((np.asarray(x.sum(axis=1)).ravel() > 0).all(), 'E_ZERO_LIBRARY', 'Zero count library')
    require(obj.n_obs * obj.n_vars <= 20_000_000, 'E_RESOURCE', 'Original dense fit exceeds profile bound')
    return dict(matrix=(obj, x), design=design, contrast_vector=vector, design_encoding=encoding,
                replicate_type=next(iter(types)), independence_verification='metadata_consistency_only')
