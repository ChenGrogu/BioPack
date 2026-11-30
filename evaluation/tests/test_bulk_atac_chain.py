"""Synthetic boundary checks only; these fixtures are not scientific evidence."""
import anndata as ad
import numpy as np
import pandas as pd
import pytest
from scipy import sparse
from biopack.common import BioPackError, ROOT, read_json, sha256
from biopack.validation import validate_inputs, validate_output
from biopack.atac_region_counts import saf
from evaluation.tests.test_atac_bam import bam


@pytest.fixture
def culture(tmp_path):
    obs = pd.DataFrame(dict(sample_id=['s0','s1','s2','s3'],
        biological_replicate_id=['r0','r1','r2','r3'], source_unit_id=['b0','b1','b2','b3'],
        replicate_type='independent_biological_culture', donor_id=['lineA']*2+['lineB']*2,
        condition=['A','A','B','B'], source_accession=['accession0','accession1','accession2','accession3'],
        source_evidence_status='producer_metadata', source_evidence_version='v1')).set_index('sample_id',drop=False)
    obj = ad.AnnData(X=None, obs=obs, var=pd.DataFrame(dict(chrom=['chr1']*3,start=[0,10,20],end=[10,20,30]),index=['rA','rB','rC']))
    obj.layers['counts'] = sparse.csr_matrix(np.arange(12).reshape(4,3)+1)
    schema = read_json(ROOT/'data_types/bulk_atac_paired_region_counts.schema.json')
    meta = {k:v['const'] for k,v in schema['properties'].items() if 'const' in v and k not in ('format','axis')}
    meta.update(species='human',feature_version='regions-v1',assembly='GRCh38',region_set_version='regions-v1')
    obj.uns['biopack'] = meta
    p=tmp_path/'counts.h5ad';obj.write_h5ad(p)
    desc=dict(meta,path=p.name,sha256=sha256(p),format='h5ad',axis='observations_by_features',layer='counts')
    req=dict(protocol_version='1.0.0',contract_id='differential_accessibility/biological_region_counts@1.0.0',
        inputs=dict(matrix=desc),parameters=dict(contrast=dict(column='condition',numerator='B',denominator='A'),alpha=.05,categorical_covariates=[]),
        execution=dict(seed=17,cpus=1,memory_mb=1024,timeout_seconds=60,network=False))
    return tmp_path,p,obj,req


def test_cultures_not_fabricated_as_unique_human_donors(culture):
    root,_,_,req=culture
    _,loaded=validate_inputs(req,root)
    assert loaded['design']['condition_1'].tolist()==[0,0,1,1]
    assert loaded['replicate_type']=='independent_biological_culture'
    assert loaded['independence_verification']=='metadata_consistency_only'


@pytest.mark.parametrize('change,code',[
    ('technical','E_REPLICATES'),('repeated_unit','E_ID'),('repeated_replicate','E_ID'),
    ('fake_subjects','E_ID'),('mixed_units','E_REPLICATES'),('program_proven','E_REPLICATES'),
    ('confounded','E_DESIGN'),('ignored_batch','E_DESIGN'),('identity_covariate','E_DESIGN'),
    ('fractional','E_SCALE'),('normalized','E_SCHEMA'),('insertion_unit','E_SCHEMA'),
    ('changed_event','E_SEMANTICS'),('duplicate_regions','E_REGION'),('fractional_coordinates','E_COORDINATES'),
    ('source_missing','E_DESIGN'),('bad_contrast','E_CONTRAST')])
def test_invalid_design_or_signal_rejected(culture,change,code):
    root,p,a,req=culture
    if change=='technical':a.obs['replicate_type']='technical_replicate'
    if change=='repeated_unit':a.obs.loc['s1','source_unit_id']='b0'
    if change=='repeated_replicate':a.obs.loc['s1','biological_replicate_id']='r0'
    if change=='fake_subjects':a.obs['replicate_type']='independent_subject'
    if change=='mixed_units':
        a.obs['replicate_type']=a.obs.replicate_type.astype(object)
        a.obs.loc['s0','replicate_type']='independent_subject'
    if change=='program_proven':a.obs['source_evidence_status']='program_proven'
    if change in ('confounded','ignored_batch'):a.obs['batch']=a.obs.condition
    if change=='confounded':req['parameters']['categorical_covariates']=['batch']
    if change=='identity_covariate':req['parameters']['categorical_covariates']=['source_unit_id']
    if change=='fractional':a.layers['counts']=a.layers['counts'].astype(float)*.5
    if change=='normalized':req['inputs']['matrix']['scale']='log1p'
    if change=='insertion_unit':req['inputs']['matrix']['unit']='insertion'
    if change=='changed_event':a.uns['biopack']['counting_rule']='whole_insert_span'
    if change=='duplicate_regions':a.var.loc['rB',['start','end']]=[0,10]
    if change=='fractional_coordinates':a.var['start']=[.5,10,20]
    if change=='source_missing':a.obs.loc['s0','source_accession']=''
    if change=='bad_contrast':req['parameters']['contrast']['numerator']='C'
    a.write_h5ad(p);req['inputs']['matrix']['sha256']=sha256(p)
    with pytest.raises(BioPackError) as caught:validate_inputs(req,root)
    assert caught.value.code==code


def test_differential_missing_statistics_cannot_claim_tested(culture):
    root,_,_,req=culture;_,loaded=validate_inputs(req,root)
    t=pd.DataFrame(dict(feature_id=['rA','rB','rC'],effect=[1,2,3],effect_kind='log2_fold_change',statistic=[1,2,3],pvalue=[.1,.2,.3],padj=[.3,None,.3],test_status='tested'))
    p=root/'result.tsv';t.to_csv(p,sep='\t',index=False)
    with pytest.raises(BioPackError,match='lacks a statistic'):
        validate_output(req,loaded,dict(path=p.name,sha256=sha256(p),format='tsv',semantic_type='differential_features'),root)


@pytest.fixture
def counting(tmp_path):
    path=tmp_path/'input.bam';bam(path)
    sizes=tmp_path/'sizes.tsv';sizes.write_text('chr1\t100\n')
    bed=tmp_path/'regions.bed';bed.write_text('chr1\t0\t10\tfirst\nchr1\t10\t20\tsecond\n')
    s=read_json(ROOT/'task_specs/region_quantification/bulk_paired_fragment_overlaps/input.schema.json')
    inputs={}
    for role,spec in s['properties'].items():
        inputs[role]={k:v['const'] if 'const' in v else 'v1' for k,v in spec['properties'].items()}
    for role,p in [('alignment',path),('genome_sizes',sizes),('regions',bed)]:
        inputs[role].update(path=p.name,sha256=sha256(p),assembly='GRCh38',species='human')
    inputs['alignment'].update(sample_id='s1',biological_replicate_id='b1',included_chromosomes=['chr1'],minimum_mapping_quality=0)
    inputs['regions']['chromosome_style']='chr'
    req=dict(protocol_version='1.0.0',contract_id='region_quantification/bulk_paired_fragment_overlaps@1.0.0',inputs=inputs,parameters={},execution=dict(seed=17,cpus=1,memory_mb=1024,timeout_seconds=60,network=False))
    return tmp_path,bed,req


def test_bed_to_saf_boundary_and_requested_order(counting):
    root,_,req=counting;_,loaded=validate_inputs(req,root)
    out=saf(loaded['regions'])
    assert out.GeneID.tolist()==['first','second']
    assert out.Start.tolist()==[1,11] and out.End.tolist()==[10,20]


@pytest.mark.parametrize('text,code',[
    ('chr1\t0\t101\tout\n','E_COORDINATES'),
    ('chr2\t0\t10\tout\n','E_ASSEMBLY'),
    ('chr1\t0\t10\ta\nchr1\t0\t10\tb\n','E_REGION'),
    ('chr1\t0\t10\ta\nchr1\t10\t20\ta\n','E_ID'),
    ('chr1\t0.5\t10\ta\n','E_COORDINATES')])
def test_region_identity_rejections(counting,text,code):
    root,bed,req=counting;bed.write_text(text);req['inputs']['regions']['sha256']=sha256(bed)
    with pytest.raises(BioPackError) as caught:validate_inputs(req,root)
    assert caught.value.code==code


def test_count_output_semantics_and_coordinates(counting):
    root,_,req=counting;_,loaded=validate_inputs(req,root)
    obs=pd.DataFrame(dict(sample_id=['s1'],biological_replicate_id=['b1']),index=['s1'])
    var=loaded['regions'].set_index('region_id')[['chrom','start','end']]
    a=ad.AnnData(X=None,obs=obs,var=var);a.layers['counts']=sparse.csr_matrix([[2,3]])
    a.uns['biopack']=dict(modality='atac',scale='raw_counts',unit='fragment',observation_unit='biological_sample',
        semantic_type='bulk_atac_paired_region_counts',normalization='none',
        counting_rule='one_fragment_per_region_if_any_aligned_mate_overlaps',
        multiple_region_policy='count_once_in_each_overlapping_region',source_kind='observed',
        species='human',assembly='GRCh38',region_set_version='v1',feature_version='v1',
        coordinates='0-based-half-open',feature_namespace='region_id')
    a.uns['assignment_summary']={'Assigned':4,'Unassigned_NoFeatures':3}
    p=root/'output.h5ad';a.write_h5ad(p)
    output=dict(path=p.name,format='h5ad',semantic_type='region_counts',sha256=sha256(p))
    # Sum5 != Assigned4 is valid when a fragment overlaps two regions (-O).
    assert validate_output(req,loaded,output,root)
    a.var.loc['second','start']=11;a.write_h5ad(p);output['sha256']=sha256(p)
    with pytest.raises(BioPackError,match='coordinates changed'):validate_output(req,loaded,output,root)
