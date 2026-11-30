"""Fixed bridges to pinned original IReNA functions; no algorithm generation at run time."""
from pathlib import Path
import json,subprocess
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse,io
from biopack.common import require,resolve,sha256,write_json,read_json
from biopack.validation import matrix,table,ids

def network(path):
    x=pd.read_csv(path,sep='\t',keep_default_na=False)
    require({'tf_id','target_id','score','score_kind','rank','effect_sign'}<=set(x),'E_COLUMNS','Incomplete network table')
    require(not x[['tf_id','target_id']].duplicated().any(),'E_ID','Duplicate network edges')
    require(x.tf_id.ne('').all() and x.target_id.ne('').all() and x.score_kind.ne('').all(),'E_ID','Empty network identity or score kind')
    require(np.isfinite(pd.to_numeric(x.score,errors='coerce')).all(),'E_SCORE','Nonfinite network score')
    require(list(pd.to_numeric(x['rank'],errors='coerce'))==list(range(1,len(x)+1)),'E_RANK','Rank must be contiguous in output order')
    require(x.effect_sign.astype(str).isin(['','-1','0','1']).all(),'E_SCORE','Unknown effect sign')
    return x

def profiles(path):
    a=ad.read_h5ad(path)
    ids(a.obs_names,'bin IDs');ids(a.var_names,'profile gene IDs')
    require(a.uns.get('semantic_type')=='pseudotime_binned_expression_profiles','E_SEMANTICS','Expected binned expression, not biological pseudobulk')
    require({'module_id','gene_symbol'}<=set(a.var),'E_COLUMNS','Missing gene module assignments')
    require(a.var.module_id.astype(str).str.fullmatch('[1-9][0-9]*').all(),'E_MODULE','Invalid module ID')
    require(np.isfinite(a.X.data if sparse.issparse(a.X) else a.X).all(),'E_VALUES','Nonfinite profiles')
    return a

def inputs(req,base):
    d=req['inputs'];task=req['contract_id'].split('/')[0];loaded={}
    for role,v in d.items():
        p=resolve(base,v['path']);require(p.is_file() and sha256(p)==v['sha256'],'E_CHECKSUM','Input checksum mismatch: '+role)
        if role in ('matrix','pseudotime'): loaded[role]=matrix(v,base)
        elif role=='network':loaded[role]=network(p)
        elif role=='profiles':loaded[role]=profiles(p)
        elif role=='regions':
            x=table(p,['feature_id','chrom','start','end'])
            ids(x.feature_id,'region gene IDs')
            for col in ('start','end'):x[col]=pd.to_numeric(x[col],errors='coerce')
            require(np.isfinite(x[['start','end']]).all().all() and (x.start>=0).all() and (x.end>x.start).all() and (x[['start','end']]%1==0).all().all(),'E_COORDINATES','Invalid BED0 intervals')
            loaded[role]=x
        elif role=='tfs':
            x=table(p,['feature_id']);ids(x.feature_id,'TF IDs');loaded[role]=x
    if task=='trajectory_inference':
        a,x=loaded['matrix'];require(a.n_obs>=4 and a.n_vars>=3,'E_EMPTY','Trajectory requires at least four cells and three genes')
        require((np.asarray(x.sum(axis=1)).ravel()>0).all(),'E_ZERO_LIBRARY','Empty cells')
    if task=='gene_module_detection':
        a,x=loaded['matrix'];b,_=loaded['pseudotime']
        require(a.obs_names.equals(b.obs_names) and a.var_names.equals(b.var_names),'E_ID','RNA and pseudotime axes differ')
        require('Pseudotime' in b.obs and np.isfinite(b.obs.Pseudotime).all() and b.obs.Pseudotime.nunique()>1,'E_PSEUDOTIME','Missing or degenerate pseudotime')
        require('gene_symbol' in a.var,'E_ID','var.gene_symbol is required for lossless original-method mapping')
        require(req['parameters']['n_modules']<=a.n_vars and req['parameters']['n_bins']<=a.n_obs,'E_PARAMETER','Too many modules/bins')
    if task=='grn_inference':
        a,x=loaded['matrix'];require(set(loaded['tfs'].feature_id)<=set(a.var_names),'E_ID','Unknown candidate TF')
        for key in ('species','feature_namespace','feature_version'):require(d['matrix'][key]==d['tfs'][key],'E_SEMANTICS','TF/matrix namespace or species differs')
    if task=='grn_refinement':
        universe=set(loaded['regions'].feature_id)
        require(set(loaded['network'].tf_id)|set(loaded['network'].target_id)<=universe,'E_ID','Network genes missing from region universe')
    if task=='regulatory_module_analysis':
        universe=set(loaded['profiles'].var_names)
        require(set(loaded['network'].tf_id)|set(loaded['network'].target_id)<=universe,'E_ID','Network genes missing from modules')
        require(len(loaded['network'])>0,'E_EMPTY','Module inference needs observed candidate edges')
    return loaded

def _call(stage,req,out):
    write_json(out/'native-parameters.json',{'stage':stage,'seed':req['execution']['seed'],**req['parameters']})
    script=Path(__file__).with_name('irena_steps.R')
    log=out/'logs'/'original-method.log';log.parent.mkdir(exist_ok=True)
    with log.open('w') as stream:
        p=subprocess.run(['Rscript',str(script),str(out)],stdout=stream,stderr=subprocess.STDOUT,timeout=req['execution']['timeout_seconds'])
    require(p.returncode==0,'E_ORIGINAL_METHOD',log.read_text(errors='replace')[-2200:])
    return {'original_entrypoint_stage':stage,'r_bridge_sha256':sha256(script),'upstream_commit':'7441264a37676f6e3e2eb34f6e2419e4eb1007a5','dependency_repair':'igraph 1.6.0 for Monocle nei API; no source algorithm patch'}

def run(req,loaded,out):
    task=req['contract_id'].split('/')[0];out=Path(out)
    if task=='grn_refinement':
        desc=req['inputs']['regions']
        require(desc['assembly']=='GRCh38' and desc['species']=='Homo sapiens' and desc['feature_namespace']=='ensembl_gene','E_ASSET','Current pinned assets require human GRCh38 Ensembl gene identities')
        require(loaded['regions'].chrom.eq('chr20').all(),'E_ASSET','Development reference covers chr20 only; full-genome support not registered')
    if 'matrix' in loaded:
        a,x=loaded['matrix'];io.mmwrite(out/'matrix.mtx',sparse.csr_matrix(x).T)
        pd.DataFrame({'feature_id':a.var_names,'gene_symbol':a.var.get('gene_symbol',pd.Series(a.var_names,index=a.var_names))}).to_csv(out/'genes.tsv',sep='\t',index=False)
        pd.DataFrame({'object_id':a.obs_names}).to_csv(out/'objects.tsv',sep='\t',index=False)
    if 'pseudotime' in loaded: loaded['pseudotime'][0].obs[['Pseudotime']].to_csv(out/'pseudotime.tsv',sep='\t',index=False)
    if 'network' in loaded:loaded['network'].to_csv(out/'network.tsv',sep='\t',index=False)
    if 'regions' in loaded:loaded['regions'].to_csv(out/'regions.tsv',sep='\t',index=False)
    if 'tfs' in loaded:loaded['tfs'].to_csv(out/'tfs.tsv',sep='\t',index=False)
    if 'profiles' in loaded:
        a=loaded['profiles'];v=a.X.toarray() if sparse.issparse(a.X) else a.X
        pd.DataFrame(v.T,index=a.var_names).assign(KmeansGroup=a.var.module_id.to_numpy(),Symbol=a.var.gene_symbol.to_numpy()).to_csv(out/'profiles.tsv',sep='\t')
    transformation=_call(task,req,out)
    if task=='trajectory_inference':
        a,x=loaded['matrix'];b=a.copy();t=pd.read_csv(out/'native-pseudotime.tsv',sep='\t',index_col=0)
        require(set(t.index)==set(a.obs_names),'E_OUTPUT','Original trajectory lost cells')
        b.obs['Pseudotime']=t.loc[a.obs_names,'Pseudotime'].to_numpy()
        b.uns['pseudotime']={'origin':'algorithm_selected_root','meaning':'inferred_order_not_real_time','method':'Monocle2 DDRTree'}
        b.write_h5ad(out/'core.h5ad');fmt='h5ad';sem='rna_counts_with_pseudotime'
    elif task=='gene_module_detection':
        a,x=loaded['matrix'];t=pd.read_csv(out/'native-modules.tsv',sep='\t',index_col=0).loc[a.var_names]
        columns=[c for c in t if c!='KmeansGroup']
        b=ad.AnnData(t[columns].to_numpy().T,obs=pd.DataFrame(index=columns),var=a.var.copy())
        b.var['module_id']=t.KmeansGroup.astype(str).to_numpy();b.uns['semantic_type']='pseudotime_binned_expression_profiles'
        b.uns['observation_unit']='pseudotime_bin_not_biological_sample';b.uns['scale']='row_zscore_after_binning'
        b.write_h5ad(out/'core.h5ad');fmt='h5ad';sem='pseudotime_binned_expression_profiles'
    elif task in ('grn_inference','grn_refinement'):
        t=pd.read_csv(out/'native-edges.tsv',sep='\t',keep_default_na=False)
        if task=='grn_inference':
            t=t.rename(columns={'regulatoryGene':'tf_id','targetGene':'target_id','weight':'score'})
            t=t[t.tf_id.isin(loaded['tfs'].feature_id)].copy();t['score_kind']='GENIE3_importance';t['effect_sign']=''
            t=t.sort_values(['score','tf_id','target_id'],ascending=[False,True,True])
        else:
            keys=pd.MultiIndex.from_frame(t[['tf_id','target_id']])
            t=loaded['network'].set_index(['tf_id','target_id']).loc[keys].reset_index()
        t['rank']=range(1,len(t)+1)
        t[['tf_id','target_id','score','score_kind','rank','effect_sign']].to_csv(out/'core.tsv',sep='\t',index=False)
        fmt='tsv';sem='network'
    else:fmt='json';sem='regulatory_module_statistics'
    path=out/('core.'+fmt)
    return {'path':path.name,'format':fmt,'semantic_type':sem,'sha256':sha256(path)},[transformation]

def outputs(req,loaded,core,base):
    p=resolve(base,core['path']);require(p.is_relative_to(Path(base).resolve()) and p.is_file() and sha256(p)==core['sha256'],'E_OUTPUT','Invalid output path/checksum')
    task=req['contract_id'].split('/')[0]
    if task=='trajectory_inference':
        b=ad.read_h5ad(p);a,x=loaded['matrix']
        require(b.obs_names.equals(a.obs_names) and b.var_names.equals(a.var_names),'E_OUTPUT','Trajectory changed identity/order')
        require((sparse.csr_matrix(b.X)-sparse.csr_matrix(a.X)).nnz==0,'E_OUTPUT','Trajectory changed expression')
        require('Pseudotime' in b.obs and np.isfinite(b.obs.Pseudotime).all() and (b.obs.Pseudotime>=0).all(),'E_OUTPUT','Invalid pseudotime')
    elif task=='gene_module_detection':
        b=profiles(p);a=loaded['matrix'][0]
        require(b.var_names.equals(a.var_names) and b.var.module_id.nunique()==req['parameters']['n_modules'],'E_OUTPUT','Lost genes or wrong module count')
        require(1<b.n_obs<=req['parameters']['n_bins'],'E_OUTPUT','Invalid retained bin count')
    elif task in ('grn_inference','grn_refinement'):
        b=network(p)
        if task=='grn_inference':
            a=loaded['matrix'][0]
            require(len(b)>0 and set(b.tf_id)<=set(loaded['tfs'].feature_id) and set(b.target_id)<=set(a.var_names),'E_OUTPUT','GRN returned unknown genes or no edges')
        else:
            original=loaded['network'].set_index(['tf_id','target_id']);new=b.set_index(['tf_id','target_id'])
            require(new.index.isin(original.index).all(),'E_OUTPUT','Refinement invented edges')
            for col in ('score','score_kind','effect_sign'):require(new[col].astype(str).equals(original.loc[new.index,col].astype(str)),'E_OUTPUT','Refinement changed original edge meaning')
    else:
        result=read_json(p)
        require(set(result)=={'tf_module_links','module_links','score_semantics','input_edges'},'E_OUTPUT','Unexpected module result structure')
        require(result['input_edges']==len(loaded['network']),'E_OUTPUT','Wrong input edge count')
        genes=set(loaded['profiles'].var_names);modules=set(loaded['profiles'].var.module_id.astype(str))
        for row in result['tf_module_links']:
            require(set(row)=={'tf_id','source_module','target_module','sign','tf_wide_log_fdr','adjusted_p'},'E_OUTPUT','Incomplete TF/module result')
            require(row['tf_id'] in genes and str(row['source_module']) in modules and str(row['target_module']) in modules,'E_OUTPUT','Unknown network identity')
            require(row['sign'] in (-1,1) and 0<=row['adjusted_p']<=1,'E_OUTPUT','Invalid sign or adjusted p')
            require(row['tf_wide_log_fdr'] is None or np.isfinite(row['tf_wide_log_fdr']) and row['tf_wide_log_fdr']>=0,'E_OUTPUT','Invalid TF-level significance')
        for row in result['module_links']:
            require(set(row)=={'source_module','target_module','sign','mean_correlation','p_value','negative_log10_adj_p'},'E_OUTPUT','Incomplete module result')
            require(str(row['source_module']) in modules and str(row['target_module']) in modules and row['sign'] in (-1,1),'E_OUTPUT','Invalid module edge')
            require(-1<=row['mean_correlation']<=1 and 0<=row['p_value']<=1,'E_OUTPUT','Invalid module statistics')
    return True
