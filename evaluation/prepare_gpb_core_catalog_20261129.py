"""Prepare an isolated catalogue-completion candidate; leave prior freezes intact."""
import copy
from pathlib import Path
import shutil
import sys
import numpy as np
import pandas as pd
import anndata as ad
from scipy import sparse
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT,read_json,write_json,sha256,require
from biopack.atac_representation import region_digest

PROFILES = {
 'annotation':'task_specs/cell_annotation/reference_transfer_v2',
 'bulk':'task_specs/differential_expression/bulk_design_counts',
 'atac':'task_specs/dimensionality_reduction/atac_binary_embedding',
}


def main():
    source=ROOT/'.development/gpb-0.8.4rc2'; target=ROOT/'.development/gpb-0.8.4rc3'
    out=ROOT/'artifacts/gpb-core-completion-20261129';out.mkdir(exist_ok=False)
    manifest=read_json(ROOT/'artifacts/gpb-implementation-20261129/candidate-084rc2/wheel-check-01/source-manifest.json')
    target.mkdir(exist_ok=False)
    for name,digest in manifest['files'].items():
        original=source/name;require(sha256(original)==digest,'E_FROZEN','rc2 source changed: '+name)
        dest=target/name;dest.parent.mkdir(parents=True,exist_ok=True);shutil.copyfile(original,dest)
    for name in ('pyproject.toml','biopack/__init__.py'):
        p=target/name;p.write_text(p.read_text(encoding='utf8').replace('0.8.4rc2','0.8.4rc3'),encoding='utf8')
    rng=np.random.default_rng(20261129); rows=[]
    for kind,relative in PROFILES.items():
        folder=target/relative;spec=read_json(folder/'spec.json');examples=folder/'examples';examples.mkdir()
        dtype={'annotation':'rna_log_matrix','bulk':'bulk_rna_observed_counts','atac':'atac_region_presence'}[kind]
        props=read_json(target/'data_types'/f'{dtype}.schema.json')['properties']
        desc={k:v['const'] for k,v in props.items() if 'const' in v}
        desc.update(layer='X',species='Homo sapiens',feature_version='synthetic-fixture-v1',normalization='none')
        req=dict(protocol_version='1.0.0',contract_id=spec['contract_id'],inputs={},parameters={},
                 execution=dict(seed=17,cpus=1,memory_mb=1024,timeout_seconds=60,network=False))
        if kind=='atac':
            n,m=12,8
            var=pd.DataFrame({'chrom':['chr1']*m,'start':np.arange(m)*1000,'end':np.arange(m)*1000+100})
            var.index=[f'GRCh38:chr1:{s}-{e}' for s,e in zip(var.start,var.end)];var['region_id']=var.index
            x=rng.integers(0,2,size=(n,m));x[:,0]=1;x[0,:]=1
            obs=pd.DataFrame({'sample_id':['synthetic_sample']*n},index=[f'cell_{i}' for i in range(n)])
            desc.update(assembly='GRCh38',region_set_version='synthetic-fixture-v1',chromosome_style='chr',
                region_set_sha256=region_digest('GRCh38',var),source_sha256=sha256(Path(__file__)),
                producer='BioPack synthetic validation fixture',producer_version='1',source_counting_unit='insertion')
            objects={'matrix':ad.AnnData(sparse.csr_matrix(x),obs=obs,var=var)};req['parameters']={'n_components':3}
        elif kind=='bulk':
            n,m=8,12;names=[f'sample_{i}' for i in range(n)]
            obs=pd.DataFrame({'sample_id':names,'donor_id':[f'donor_{i}' for i in range(n)],
                'source_subject_id':[f'subject_{i}' for i in range(n)],'condition':['control']*4+['treated']*4,
                'batch':['b1','b2']*4},index=names)
            desc.update(unit='fragment',feature_namespace='gene_symbol');x=rng.poisson(20,size=(n,m));x[:,-1]=0
            objects={'matrix':ad.AnnData(sparse.csr_matrix(x),obs=obs,var=pd.DataFrame(index=[f'GENE_{i}' for i in range(m)]))}
            req['parameters']=dict(contrast=dict(column='condition',numerator='treated',denominator='control'),alpha=.05,categorical_covariates=['batch'])
        else:
            desc.update(feature_namespace='gene_symbol',normalization='library_size_10000_log1p')
            objects={}
            for role,n in [('query',12),('reference',16)]:
                counts=rng.poisson(5,size=(n,8));x=np.log1p(counts/counts.sum(axis=1)[:,None]*10000)
                obs=pd.DataFrame({'sample_id':[f'synthetic_{role}']*n},index=[f'{role}_{i}' for i in range(n)])
                if role=='reference':obs['label']=['type_A']*(n//2)+['type_B']*(n//2)
                objects[role]=ad.AnnData(sparse.csr_matrix(x),obs=obs,var=pd.DataFrame(index=[f'GENE_{i}' for i in range(8)]))
        for role,obj in objects.items():
            obj.uns['biopack']={**desc,'evidence_kind':'measured','example_kind':'synthetic_validation_fixture_not_biological_evidence'}
            p=examples/f'{role}.h5ad';obj.write_h5ad(p,compression='gzip')
            req['inputs'][role]={**desc,'path':p.name,'sha256':sha256(p),'format':'h5ad'}
        write_json(examples/'valid-request.json',req)
        entries=[]
        def add_case(name,phase,expected,request_file='valid-request.json',error=None,output=None):
            case=dict(format='biopack.validation-example/1.0',id=f'{kind}_{name}',contract_id=spec['contract_id'],
                scope='synthetic_validation_only',phase=phase,expected=expected,expected_error_code=error,
                request=request_file,request_sha256=sha256(examples/request_file))
            if output:case['output']=output
            p=examples/f'{name}.case.json';write_json(p,case)
            entries.append(dict(path=p.relative_to(target).as_posix(),sha256=sha256(p),kind='executable_content_example',scope='synthetic_validation_only'))
        add_case('valid_input','input','accepted')
        role='query' if kind=='annotation' else 'matrix'
        # Corrupt actual contents, then update the descriptor checksum. These
        # checks therefore exercise semantics rather than accidental hash errors.
        faults=['axis','prediction'] if kind!='atac' else ['nonbinary','region']
        if kind=='annotation':faults+=['empty_sample']
        if kind=='bulk':faults+=['repeated_subject','confounded_batch']
        for fault in faults:
            obj=objects[role].copy(); bad=copy.deepcopy(req);error='E_SEMANTICS'
            if fault=='axis':obj.uns['biopack']['axis']='features_by_observations'
            elif fault=='prediction':obj.uns['biopack']['evidence_kind']='predicted'
            elif fault=='empty_sample':obj.obs['sample_id']=obj.obs.sample_id.astype(str);obj.obs.iloc[0,obj.obs.columns.get_loc('sample_id')]='';error='E_ID'
            elif fault=='repeated_subject':obj.obs.iloc[1,obj.obs.columns.get_loc('source_subject_id')]=obj.obs.source_subject_id.iloc[0];error='E_ID'
            elif fault=='confounded_batch':obj.obs['batch']=list(obj.obs.condition);error='E_DESIGN'
            elif fault=='nonbinary':obj.X[0,0]=2;error='E_SCALE'
            elif fault=='region':obj.var.iloc[0,obj.var.columns.get_loc('start')]=-1;error='E_COORDINATES'
            file=examples/f'invalid-{fault}.h5ad';obj.write_h5ad(file,compression='gzip')
            bad['inputs'][role].update(path=file.name,sha256=sha256(file))
            request=f'invalid-{fault}.json';write_json(examples/request,bad)
            add_case(fault,'input','rejected',request,error)
        if kind=='annotation':
            tab=pd.DataFrame(dict(object_id=objects['query'].obs_names,label=['type_A']*12,
                assignment_status=['assigned']*12,score=['0.3']*12,score_kind=['synthetic_margin_fixture']*12))
            tab.loc[0,['label','assignment_status','score','score_kind']]=['','unassigned','','not_available']
            tab.to_csv(examples/'valid-core.tsv',sep='\t',index=False)
            bad=tab.copy();bad.loc[1,'label']='absent_reference_label';bad.to_csv(examples/'invalid-core.tsv',sep='\t',index=False)
        elif kind=='bulk':
            tab=pd.DataFrame(dict(feature_id=objects['matrix'].var_names,effect=[0.2]*12,
                effect_kind=['log2_fold_change']*12,statistic=[1.2]*12,pvalue=[.3]*12,padj=[.4]*12,test_status=['tested']*12))
            tab.loc[11,['effect','statistic','pvalue','padj']]=np.nan;tab.loc[11,'test_status']='filtered_or_unestimable'
            tab.to_csv(examples/'valid-core.tsv',sep='\t',index=False)
            bad=tab.copy();bad.loc[0,'pvalue']=1.5;bad.to_csv(examples/'invalid-core.tsv',sep='\t',index=False)
        else:
            embedded=ad.AnnData(rng.normal(size=(12,3)),obs=objects['matrix'].obs.copy(),var=pd.DataFrame(index=['dimension_1','dimension_2','dimension_3']))
            embedded.uns['biopack']=dict(semantic_type='embedding',modality='atac',scale='embedding',unit='latent_coordinate',
                source_contract_id=spec['contract_id'],source_matrix_sha256=req['inputs']['matrix']['sha256'],
                source_region_set_sha256=desc['region_set_sha256'],method='synthetic_validation_fixture')
            embedded.write_h5ad(examples/'valid-core.h5ad')
            bad=embedded.copy();bad.obs_names=list(reversed(bad.obs_names));bad.write_h5ad(examples/'invalid-core.h5ad')
        for state in ('valid','invalid'):
            p=examples/(f'{state}-core.h5ad' if kind=='atac' else f'{state}-core.tsv')
            output=dict(path=p.name,sha256=sha256(p),format='h5ad' if kind=='atac' else 'tsv',semantic_type=spec['outputs']['core']['semantic_type'])
            add_case(state+'_output','output','accepted' if state=='valid' else 'rejected',error=None if state=='valid' else 'E_OUTPUT',output=output)
        spec['examples']=entries
        spec['validation_gaps']=[
            'Lifecycle review remains draft: synthetic installed examples and retained real analyses are separate evidence.',
            'Source declarations cannot independently certify biological origin, pairing or statistical independence.',
            'Prospective source-only automatic onboarding and independent human source review remain not_run.']
        spec['history'].append(dict(version=spec['schema_version'],change='2026-11-29 documentation/portable validation examples only; request, parameter, output schemas and scientific criteria unchanged.'))
        spec['example_policy']='Synthetic fixtures exercise file and semantic checks only. They are never registered as method outputs or scientific/container analysis acceptance.'
        if kind=='annotation':
            spec['name']['en']='Measured RNA reference label transfer'
            spec['aliases']=['reference-based cell annotation','参考集标签转移']
            for role in spec['inputs']:
                role.update(format='h5ad',organization='observations x ordered genes, explicitly named X/layer; obs.sample_id; reference additionally obs.label',unit='log_expression',data_type_schema='data_types/rna_log_matrix.schema.json')
        else:
            fields=spec['outputs']['core']['fields']
            types=({'feature_id':'nonempty string; exact input var_names order','effect':'finite real or empty; log2 numerator/denominator',
                'effect_kind':'constant log2_fold_change','statistic':'finite real or empty; native statistic identified in provenance',
                'pvalue':'finite real in [0,1] or empty','padj':'finite real in [0,1] or empty; correction scope recorded',
                'test_status':'tested | filtered_or_unestimable'} if kind=='bulk' else
                {'X':'finite real n_cells x n_components matrix; no all-zero matrix','obs_names':'unique strings; exactly input cell order',
                 'obs.sample_id':'nonempty identity values equal to input in order','var_names':'dimension_1 ... dimension_K strings',
                 'uns.biopack':'required semantic/source fields checked by biopack.atac_representation:validate_output; native method string'})
            spec['outputs']['core']['field_types']={f:types[f] for f in fields}
        code_files=['biopack/validation.py',spec['validators']['input'].split(':')[0].replace('.','/')+'.py',spec['validators']['output'].split(':')[0].replace('.','/')+'.py']
        if kind=='atac':code_files+=['biopack/atac_representation.py']
        import re
        spec['error_codes']=sorted({'E_SCHEMA','E_INPUT_MISSING','E_CHECKSUM','E_OUTPUT'}|{c for name in code_files for c in re.findall(r"['\"](E_[A-Z_]+)['\"]",(target/name).read_text(encoding='utf8'))})
        # The list is an index of shared and profile checks, not a promise that
        # every shared reader code is reachable for this particular profile.
        spec['error_code_scope']='Shared reader plus profile-specific codes; exact reachable errors are demonstrated by executable examples.'
        write_json(folder/'spec.json',spec)
        rows.append(dict(contract_id=spec['contract_id'],example_cases=len(entries),spec_sha256=sha256(folder/'spec.json')))
    write_json(out/'preparation.json',dict(status='prepared_candidate_not_validated',candidate=str(target),
        inherited_source_manifest_sha256=sha256(ROOT/'artifacts/gpb-implementation-20261129/candidate-084rc2/wheel-check-01/source-manifest.json'),
        profiles=rows,biological_fits=0,scientific_schemas_changed=False,prior_sources_modified=False))
    print(target,rows)


if __name__=='__main__':main()
