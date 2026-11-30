"""Structural and file-content validation. Draft profiles without rules fail closed."""
from pathlib import Path
import json
import numpy as np
import pandas as pd
from scipy import sparse
import anndata as ad
from jsonschema import Draft202012Validator
from referencing import Registry, Resource
from biopack.common import ROOT, BioPackError, contract, require, resolve, sha256, read_json,plugin

def schema_validate(data, path):
    if isinstance(path,dict):
        errors=list(Draft202012Validator(path).iter_errors(data))
        require(not errors,'E_SCHEMA','; '.join(f"{'/'.join(map(str,e.path))}: {e.message}" for e in errors[:5]))
        return
    path=Path(path).resolve()
    def retrieve(uri):
        from urllib.parse import urlparse, unquote
        from urllib.request import url2pathname
        p=Path(url2pathname(unquote(urlparse(uri).path))).resolve()
        require(p.is_relative_to(ROOT),"E_SCHEMA","Schema reference outside registry")
        return Resource.from_contents({"$schema":"https://json-schema.org/draft/2020-12/schema",**read_json(p)})
    schema={"$id":path.as_uri(), **read_json(path)}
    errors=list(Draft202012Validator(schema,registry=Registry(retrieve=retrieve)).iter_errors(data))
    require(not errors,"E_SCHEMA","; ".join(f"{'/'.join(map(str,e.path))}: {e.message}" for e in errors[:5]))

def table(path, columns):
    df=pd.read_csv(path,sep="\t",dtype=str,keep_default_na=False)
    require(set(columns)<=set(df.columns),"E_COLUMNS",f"Missing columns {set(columns)-set(df.columns)} in {path}")
    require(len(df)>0,"E_EMPTY",f"Empty table {path}")
    for col in columns:
        require(df[col].ne("").all(),"E_MISSING",f"Missing values in {col}")
    return df

def ids(values,what):
    values=list(map(str,values))
    require(len(values)>0 and len(set(values))==len(values) and all(v.strip() for v in values),"E_ID",f"Nonunique/empty {what}")

def matrix(d,base):
    a=ad.read_h5ad(resolve(base,d['path']))
    ids(a.obs_names,"observation IDs"); ids(a.var_names,"feature IDs")
    require(a.n_obs>0 and a.n_vars>0,"E_EMPTY","Empty matrix")
    if d['layer']=="X": x=a.X
    else:
        require(d['layer'] in a.layers,"E_LAYER",f"Missing layer {d['layer']}")
        x=a.layers[d['layer']]
    require(x is not None,"E_LAYER","Missing matrix values")
    values=x.data if sparse.issparse(x) else np.asarray(x).ravel()
    require(np.isfinite(values).all(),"E_VALUES","Nonfinite matrix")
    if d['scale'] not in ('embedding','residuals'):
        require((values>=0).all(),"E_SCALE","Negative values for nonnegative representation")
    if d['scale'] in ('raw_counts','spliced_counts','unspliced_counts'):
        require(np.equal(values,np.floor(values)).all(),"E_SCALE","Raw counts must be integers")
    meta=a.uns.get('biopack',{})
    # Old observed-RNA files may omit these fields. Preserve that declaration
    # boundary, but never ignore an explicit contradictory representation.
    for key in ('semantic_type','axis'):
        if key in meta and key in d:
            require(str(meta[key])==str(d[key]),'E_SEMANTICS',f'File/request semantic mismatch: {key}')
    if d.get('modality')=='rna' and d.get('semantic_type') in ('rna_count_matrix','rna_log_matrix','bulk_rna_observed_counts') and 'evidence_kind' in meta:
        require(meta['evidence_kind'] in ('measured','observed'),'E_SEMANTICS','Measured RNA cannot carry a prediction/estimate declaration')
    for key in ('modality','scale','unit','observation_unit','species','feature_namespace','feature_version','normalization','assembly','region_set_version','coordinates'):
        if key in d:
            require(key in meta and str(meta[key])==str(d[key]),"E_SEMANTICS",f"File/request semantic mismatch: {key}")
    require('sample_id' in a.obs and a.obs.sample_id.notna().all(),"E_ID","obs.sample_id required")
    if d.get('modality')=='atac':
        require({'chrom','start','end'}<=set(a.var.columns),"E_REGION","ATAC feature coordinates missing")
        require((a.var.start>=0).all() and (a.var.end>a.var.start).all(),"E_COORDINATES","Invalid region coordinates")
        require(not a.var[['chrom','start','end']].duplicated().any(),"E_REGION","Duplicate region coordinates")
    return (a,x)

def intervals(d,base):
    df=pd.read_csv(resolve(base,d['path']),sep='\t',header=None,names=['chrom','start','end','region_id'],usecols=range(4),dtype={'chrom':str,'region_id':str})
    ids(df.region_id,'region IDs')
    require(df[['start','end']].notna().all().all() and (df.start>=0).all() and (df.end>df.start).all(),"E_COORDINATES","Invalid BED intervals")
    require((df.start%1==0).all() and (df.end%1==0).all(),"E_COORDINATES","Noninteger intervals")
    require(df.chrom.str.startswith('chr').all() if d['chromosome_style']=='chr' else (~df.chrom.str.startswith('chr')).all(),"E_ASSEMBLY","Chromosome style mismatch")
    return df

def fragments(d,base):
    df=pd.read_csv(resolve(base,d['path']),sep='\t',header=None,names=['chrom','start','end','barcode','multiplicity'],dtype={'chrom':str,'barcode':str})
    require(len(df)>0 and df.notna().all().all(),"E_FRAGMENTS","Empty/malformed fragments")
    require((df.start>=0).all() and (df.end>df.start).all() and (df.multiplicity>=1).all(),"E_COORDINATES","Invalid fragments")
    require(((df[['start','end','multiplicity']]%1)==0).all().all(),"E_FRAGMENTS","Fragment coordinates/multiplicity must be integers")
    keys=list(zip(df.chrom,df.start,df.end,df.barcode))
    require(keys==sorted(keys),"E_SORT","Fragments must be lexicographically sorted by chrom,start,end,barcode")
    require(len(set(keys))==len(keys),"E_DUPLICATES","Collapsed fragments contain duplicate records")
    if d['index'] is not None:
        require(resolve(base,d['index']).is_file(),"E_ASSET","Declared fragment index absent")
    return df

def validate_inputs(request,base):
    schema_validate(request,ROOT/'task_specs/protocol.schema.json')
    spec=contract(request['contract_id'])
    for name,key in [('inputs','input_schema'),('parameters','parameter_schema')]: schema_validate(request[name],spec[key] if isinstance(spec[key],dict) else ROOT/spec[key])
    require(spec['validators']['input'] is not None,"E_NOT_IMPLEMENTED","Draft contract has no content validator")
    if spec['validators']['input']!='biopack.validation:validate_inputs':
        return spec,plugin(spec['validators']['input'])(request,base)
    loaded={}
    for name,d in request['inputs'].items():
        path=resolve(base,d['path'])
        require(path.is_file(),"E_INPUT_MISSING",f"Missing input: {path}")
        require(sha256(path)==d['sha256'],"E_CHECKSUM",f"Input checksum mismatch: {name}")
        kind=d['semantic_type']
        if d['format']=='h5ad': loaded[name]=matrix(d,base)
        elif kind=='genomic_intervals': loaded[name]=intervals(d,base)
        elif kind=='atac_fragments': loaded[name]=fragments(d,base)
        elif kind in ('cell_metadata','sample_metadata'):
            loaded[name]=table(path,['object_id','sample_id','barcode_namespace']); ids(loaded[name].object_id,'metadata IDs')
        elif kind=='paired_modalities': loaded[name]=table(path,['rna_id','atac_id','sample_id'])
        elif kind=='gene_features':
            loaded[name]=table(path,['feature_id']); ids(loaded[name].feature_id,'gene IDs')
        elif kind=='gene_sets':
            loaded[name]=table(path,['term','feature_id'])
            require(not loaded[name].duplicated().any(),"E_ID","Duplicate gene set member")
        else: raise BioPackError("E_NOT_IMPLEMENTED",f"No content reader for {kind}")
    task=spec['task_id']; p=request['parameters']
    if 'matrix' in loaded:
        a,x=loaded['matrix']
        if task in ('expression_normalization','accessibility_normalization'):
            require((np.asarray(x.sum(axis=1)).ravel()>0).all(),"E_ZERO_LIBRARY","Zero library size")
        if task=='dimensionality_reduction': require(p['n_components']<min(a.shape),"E_PARAMETER","n_components must be less than both matrix dimensions")
        if task=='cell_clustering': require(p['n_clusters']<=a.n_obs,"E_PARAMETER","More clusters than observations")
        if task=='feature_selection': require(p['n_features']<=a.n_vars,"E_PARAMETER","Too many requested features")
        if task=='pseudobulk_aggregation':
            require({'donor_id','condition','cell_type'}<=set(a.obs),"E_DESIGN","Missing pseudobulk fields")
            require(a.obs[['donor_id','condition','cell_type']].notna().all().all(),"E_DESIGN","Missing grouping values")
            for col in ['donor_id','condition']:
                require(a.obs.groupby('sample_id',observed=True)[col].nunique().max()==1,"E_DESIGN",f"Conflicting {col} within sample")
        if task in ('differential_expression','differential_accessibility'):
            require({'donor_id','condition'}<=set(a.obs),"E_DESIGN","Biological design fields required")
            ids(a.obs.donor_id,'independent donor IDs'); ids(a.obs.sample_id,'sample IDs')
            c=p['contrast']; require(c['numerator']!=c['denominator'],"E_CONTRAST","Identical contrast levels")
            require(set(a.obs.condition)=={c['numerator'],c['denominator']},"E_CONTRAST","Exactly two specified conditions required")
            require(a.obs.groupby('condition',observed=True).size().min()>=2,"E_REPLICATES","At least two independent donors per condition")
            require('batch' not in a.obs or a.obs.batch.nunique()==1,"E_DESIGN","This profile implementation cannot model batch covariates")
    if 'fragments' in loaded:
        f=loaded['fragments']; c=loaded['cells']; r=loaded['regions']
        require(set(f.barcode)<=set(c.object_id),"E_ID","Unknown fragment barcode")
        fd=request['inputs']['fragments']; rd=request['inputs']['regions']
        require(fd['assembly']==rd['assembly'] and fd['chromosome_style']==rd['chromosome_style'],"E_ASSEMBLY","Fragment/region reference conflict")
        require(set(c.barcode_namespace)=={fd['barcode_namespace']},"E_ID","Barcode namespace conflict")
        require(set(f.chrom)<=set(r.chrom),"E_ASSEMBLY","Regions must cover declared fragment chromosomes for this subset profile")
    if task=='cell_annotation':
        q,_=loaded['query']; r,_=loaded['reference']
        require(q.var_names.equals(r.var_names),"E_FEATURES","Reference/query features and order must match")
        require('label' in r.obs and r.obs.label.notna().all(),"E_LABELS","Reference labels missing")
        for key in ('species','feature_namespace','feature_version','normalization'):
            require(request['inputs']['query'][key]==request['inputs']['reference'][key],"E_SEMANTICS",f"Reference/query {key} conflict")
    if task=='multimodal_integration':
        r,_=loaded['rna']; a,_=loaded['atac']; pairs=loaded['pairs']
        ids(pairs.rna_id,'paired RNA IDs'); ids(pairs.atac_id,'paired ATAC IDs')
        require(set(pairs.rna_id)==set(r.obs_names) and set(pairs.atac_id)==set(a.obs_names),"E_PAIRING","Paired profile requires complete explicit mapping")
        for row in pairs.itertuples():
            require(str(r.obs.loc[row.rna_id,'sample_id'])==row.sample_id==str(a.obs.loc[row.atac_id,'sample_id']),"E_PAIRING","Pair sample conflict")
            for field in ['source_cell_id','capture_id']:
                if field in r.obs and field in a.obs:
                    require(str(r.obs.loc[row.rna_id,field])==str(a.obs.loc[row.atac_id,field]),"E_PAIRING",f"Pair conflicts with {field}")
        if request['inputs']['pairs']['pairing']=='source_verified':
            require(all(field in r.obs and field in a.obs for field in ['source_cell_id','capture_id']),"E_PAIRING","source_verified requires source IDs and capture IDs in both objects")
        require(request['inputs']['rna']['species']==request['inputs']['atac']['species'],"E_SEMANTICS","Species conflict")
    if task=='functional_enrichment':
        require(set(loaded['genes'].feature_id)<=set(loaded['background'].feature_id),"E_UNIVERSE","Target genes outside background")
        for k in ('species','feature_namespace','feature_version'):
            require(len({d[k] for d in request['inputs'].values()})==1,"E_SEMANTICS",f"Gene set {k} conflict")
    return spec,loaded

def validate_output(request,loaded,output,base):
    spec=contract(request['contract_id']); schema_validate(output,spec['output_schema'] if isinstance(spec['output_schema'],dict) else ROOT/spec['output_schema'])
    require(spec['validators']['output'] is not None,'E_NOT_IMPLEMENTED','Draft contract lacks an output validator')
    if spec['validators']['output']!='biopack.validation:validate_output':
        return plugin(spec['validators']['output'])(request,loaded,output,base)
    path=resolve(base,output['path'])
    require(path.is_relative_to(Path(base).resolve()) and path.is_file(),"E_OUTPUT","Output path must exist inside output directory")
    require(sha256(path)==output['sha256'],"E_OUTPUT","Output hash mismatch")
    semantic=output['semantic_type']
    a=loaded.get('matrix',loaded.get('query',(None,None)))[0]
    if output['format']=='h5ad':
        out=ad.read_h5ad(path); ids(out.obs_names,'output observation IDs'); ids(out.var_names,'output feature IDs')
        values=out.X.data if sparse.issparse(out.X) else out.X
        require(values is not None and np.isfinite(values).all(),"E_OUTPUT","Nonfinite/absent output matrix")
        if semantic in ('expression','accessibility','embedding'):
            require(out.obs_names.equals(a.obs_names),"E_OUTPUT","Output observation order changed")
        if semantic in ('expression','accessibility'):
            require(out.var_names.equals(a.var_names),"E_OUTPUT","Feature order changed")
            require((values>=0).all(),"E_OUTPUT","Negative transformed values")
        if semantic in ('region_counts','pseudobulk_counts'):
            require('counts' in out.layers,"E_OUTPUT","Missing output counts layer")
            v=out.layers['counts'].data if sparse.issparse(out.layers['counts']) else out.layers['counts']
            require(np.isfinite(v).all() and (v>=0).all() and (v==np.floor(v)).all(),"E_OUTPUT","Invalid output counts")
        if semantic=='region_counts':
            require(list(out.obs_names)==list(loaded['cells'].object_id) and list(out.var_names)==list(loaded['regions'].region_id),"E_OUTPUT","Region count identity/order mismatch")
        if semantic=='embedding': require(out.n_vars==request['parameters']['n_components'],"E_OUTPUT","Wrong embedding dimensions")
        if semantic=='pseudobulk_counts':
            require({'n_cells','sample_id','donor_id','condition','cell_type'}<=set(out.obs) and 'source_mapping' in out.uns,"E_OUTPUT","Incomplete aggregation provenance")
        if semantic=='joint_embedding':
            require({'rna_id','atac_id'}<=set(out.obs),"E_OUTPUT","Missing joint identities")
    elif output['format']=='bed':
        out=pd.read_csv(path,sep='\t',header=None)
        require(len(out)>0 and out.shape[1]==5,"E_OUTPUT","Expected BED5 with source IDs")
        require((out[1]>=0).all() and (out[2]>out[1]).all(),"E_OUTPUT","Invalid output intervals")
    else:
        out=pd.read_csv(path,sep='\t',keep_default_na=False)
        require(set(spec['outputs']['core']['fields'])<=set(out),"E_OUTPUT","Missing result columns")
        require(len(out)>0,"E_OUTPUT","Empty core result")
        if 'object_id' in out:
            expected=list(a.obs_names) if a is not None else list(loaded['cells'].object_id)
            require(list(out.object_id)==expected,"E_OUTPUT","Missing or reordered output observations")
        if 'feature_id' in out:
            require(list(out.feature_id)==list(a.var_names),"E_OUTPUT","Output features differ from input order")
        for col in ('pvalue','padj','frip'):
            if col in out:
                nums=pd.to_numeric(out[col].replace('',np.nan))
                require(nums.dropna().between(0,1).all(),"E_OUTPUT",f"Invalid {col}")
                if nums.isna().any(): require('test_status' in out and out.loc[nums.isna(),'test_status'].ne('tested').all(),"E_OUTPUT","Null statistic without status")
        for col in ('total_counts','n_genes','n_fragments','effect','statistic'):
            if col in out:
                nums=pd.to_numeric(out[col].replace('',np.nan))
                require(np.isfinite(nums.dropna()).all(),'E_OUTPUT',f'Nonfinite {col}')
                if col in ('total_counts','n_genes','n_fragments'):
                    require(nums.notna().all() and (nums>=0).all() and (nums==np.floor(nums)).all(),'E_OUTPUT',f'Invalid count output {col}')
                elif nums.isna().any():
                    require('test_status' in out and out.loc[nums.isna(),'test_status'].ne('tested').all(),'E_OUTPUT','Null effect/statistic without reason')
        if semantic=='annotations':
            require(out.assignment_status.isin(['assigned','unassigned']).all(),"E_OUTPUT","Invalid annotation status")
            require(set(out.label)<=set(loaded['reference'][0].obs.label),"E_OUTPUT","Invented annotation label")
        if 'keep' in out: require(out.keep.isin([True,False,'True','False']).all(),"E_OUTPUT","Invalid keep mask")
    return True
