"""Independent biological samples with an explicit additive categorical design.

This is a new interface. Existing paired and fragment-only definitions stay
unchanged. Native algorithms live in separately registered adapters.
"""
import numpy as np
import pandas as pd
from biopack.common import require,resolve,sha256
from biopack.validation import matrix,ids


def design_matrix(obs,parameters):
    contrast=parameters['contrast'];covariates=parameters['categorical_covariates']
    levels=[contrast['denominator'],contrast['numerator']]+sorted(set(obs.condition)-{contrast['denominator'],contrast['numerator']})
    design=pd.DataFrame({'intercept':np.ones(len(obs))},index=obs.index)
    encoding=[]
    for column in covariates+['condition']:
        order=levels if column=='condition' else sorted(set(obs[column]))
        encoding.append({'column':column,'levels':order,'reference_level':order[0]})
        for i,level in enumerate(order[1:],1):
            name=('condition' if column=='condition' else 'cov'+str(covariates.index(column)))+'_'+str(i)
            design[name]=obs[column].eq(level).astype(float)
    c=np.zeros(design.shape[1]);c[design.columns.get_loc('condition_1')]=1
    return design,c,encoding


def validate(request,base):
    desc=request['inputs']['matrix'];path=resolve(base,desc['path'])
    require(path.is_file(),'E_INPUT_MISSING','Missing count matrix')
    require(sha256(path)==desc['sha256'],'E_CHECKSUM','Count matrix changed')
    obj,x=matrix(desc,base);obs=obj.obs;params=request['parameters'];covs=params['categorical_covariates']
    required={'sample_id','donor_id','source_subject_id','condition'}|set(covs)
    require(required<=set(obs),'E_DESIGN','Independent sample identities and declared covariates required')
    for name in required:
        require(obs[name].notna().all() and obs[name].astype(str).str.strip().ne('').all(),'E_DESIGN','Missing design values: '+name)
        require(obs[name].map(lambda v:isinstance(v,str)).all(),'E_DESIGN','Categorical design values must be strings: '+name)
    for name in ('sample_id','donor_id','source_subject_id'):ids(obs[name],name)
    require(list(obs.sample_id)==list(obj.obs_names),'E_ID','Sample identity/order differs')
    contrast=params['contrast'];a,b=contrast['numerator'],contrast['denominator']
    require(a!=b and {a,b}<=set(obs.condition),'E_CONTRAST','Contrast needs two distinct observed conditions')
    require(obs.groupby('condition',observed=True).size().min()>=2,'E_REPLICATES','Each modeled condition requires at least two independent biological samples')
    require(not set(covs)&{'sample_id','donor_id','source_subject_id','condition'},'E_DESIGN','Identity and condition columns are not nuisance covariates')
    require('batch' not in obs or obs.batch.nunique()==1 or 'batch' in covs,'E_DESIGN','A varying recorded batch must be modeled')
    require(all(obs[c].nunique()>1 for c in covs),'E_DESIGN','Constant nuisance covariate')
    design,contrast_vector,encoding=design_matrix(obs,params)
    require(len(obs)>design.shape[1] and np.linalg.matrix_rank(design.to_numpy())==design.shape[1],'E_DESIGN','Confounded or saturated additive design; effect is not estimable')
    require((np.asarray(x.sum(axis=1)).ravel()>0).all(),'E_ZERO_LIBRARY','Zero count library')
    require(obj.n_obs*obj.n_vars<=20_000_000,'E_RESOURCE','Original model dense representation exceeds declared 20 million element bound')
    return {'matrix':(obj,x),'design':design,'contrast_vector':contrast_vector,'design_encoding':encoding}


def validate_output(request,loaded,output,base):
    path=resolve(base,output['path'])
    require(path.is_relative_to(resolve(base,'.')) and path.is_file(),'E_OUTPUT','Output must exist inside result directory')
    require(sha256(path)==output['sha256'],'E_OUTPUT','Output checksum differs')
    tab=pd.read_csv(path,sep='\t',dtype=str,keep_default_na=False)
    columns={'feature_id','effect','effect_kind','statistic','pvalue','padj','test_status'}
    require(columns<=set(tab) and list(tab.feature_id)==list(loaded['matrix'][0].var_names),'E_OUTPUT','Retain exactly all input features in order')
    require(tab.effect_kind.eq('log2_fold_change').all(),'E_OUTPUT','Effect must be log2 numerator/denominator')
    require(tab.test_status.isin(['tested','filtered_or_unestimable']).all(),'E_OUTPUT','Unknown test status')
    for col in ('effect','statistic','pvalue','padj'):
        nums=pd.to_numeric(tab[col].replace('',np.nan),errors='coerce')
        require(nums.notna().eq(tab[col].ne('')).all() and np.isfinite(nums.dropna()).all(),'E_OUTPUT','Invalid numeric result: '+col)
        require(nums[tab.test_status.eq('tested')].notna().all(),'E_OUTPUT','A tested feature lacks a statistic')
        if col in ('pvalue','padj'):require(nums.dropna().between(0,1).all(),'E_OUTPUT','Probability outside [0,1]')
    return True
