"""Fixed, inspectable adapters. No runtime-generated scientific code."""
import numpy as np
import pandas as pd
import anndata as ad
from scipy import sparse, stats
from biopack.common import sha256, require

def emit(value,out,semantic):
    if isinstance(value,ad.AnnData):
        path=out/'core.h5ad'; value.write_h5ad(path); fmt='h5ad'
    else:
        path=out/('core.bed' if semantic=='regions' else 'core.tsv')
        value.to_csv(path,sep='\t',index=False,header=semantic!='regions'); fmt='bed' if semantic=='regions' else 'tsv'
    return {'path':path.name,'format':fmt,'semantic_type':semantic,'sha256':sha256(path)}

def transformed(a,x,scale,unit,normalization):
    b=ad.AnnData(X=x,obs=a.obs.copy(),var=a.var.copy())
    b.uns['biopack']=dict(a.uns['biopack'],scale=scale,unit=unit,normalization=normalization)
    return b

def scanpy_qc(req,d,out):
    import scanpy as sc
    a,x=d['matrix']; b=ad.AnnData(X=x,obs=a.obs.copy(),var=a.var.copy())
    obs,_=sc.pp.calculate_qc_metrics(b,percent_top=None,log1p=False,inplace=False)
    p=req['parameters']; frame=pd.DataFrame({'object_id':a.obs_names,'total_counts':obs.total_counts.to_numpy(),'n_genes':obs.n_genes_by_counts.to_numpy()})
    frame['keep']=(frame.total_counts>=p['min_counts'])&(frame.n_genes>=p['min_genes'])
    return emit(frame,out,'cell_quality'),[]

def scanpy_normalize(req,d,out):
    import scanpy as sc
    a,x=d['matrix']; b=ad.AnnData(X=x.copy().astype(float),obs=a.obs.copy(),var=a.var.copy())
    sc.pp.normalize_total(b,target_sum=req['parameters']['target_sum']); sc.pp.log1p(b)
    b.uns['biopack']=dict(a.uns['biopack'],scale='log1p_normalized',unit='log_expression',normalization=f"library_log1p:{req['parameters']['target_sum']}")
    return emit(b,out,'expression'),[{'operation':'library_sum_log1p','target_sum':req['parameters']['target_sum'],'input_layer':req['inputs']['matrix']['layer']}]

def scanpy_hvg(req,d,out):
    import scanpy as sc
    a,x=d['matrix']; b=ad.AnnData(X=x.copy(),obs=a.obs.copy(),var=a.var.copy())
    sc.pp.highly_variable_genes(b,n_top_genes=req['parameters']['n_features'],flavor='seurat')
    scores=b.var.dispersions_norm.fillna(0).to_numpy()
    ranks=pd.Series(-scores).rank(method='first').astype(int).to_numpy()
    return emit(pd.DataFrame({'feature_id':a.var_names,'score':scores,'rank':ranks,'selected':ranks<=req['parameters']['n_features']}),out,'selected_features'),[]

def tfidf(req,d,out):
    a,x=d['matrix']; x=sparse.csr_matrix(x,dtype=float)
    df=np.asarray((x>0).sum(axis=0)).ravel(); idf=np.zeros_like(df,dtype=float)
    np.log1p(a.n_obs/df,where=df>0,out=idf)
    y=sparse.diags(1/np.asarray(x.sum(axis=1)).ravel())@x@sparse.diags(idf)
    return emit(transformed(a,y.tocsr(),'tfidf','tfidf','tf=count/cell_total;idf=log1p(n/df)'),out,'accessibility'),[{'operation':'tfidf','formula':'TF=count/cell_total; IDF=log1p(n_cells/df); df=0 => 0'}]

def svd(req,d,out):
    from sklearn.decomposition import TruncatedSVD
    a,x=d['matrix']; p=req['parameters']
    model=TruncatedSVD(n_components=p['n_components'],random_state=p['seed'])
    z=model.fit_transform(x)
    b=ad.AnnData(z,obs=a.obs.copy()); b.uns['representation']='ATAC TF-IDF truncated SVD embedding'
    return emit(b,out,'embedding'),[]

def nmf(req,d,out):
    from sklearn.decomposition import NMF
    a,x=d['matrix']; p=req['parameters']
    z=NMF(n_components=p['n_components'],init='nndsvda',random_state=p['seed'],max_iter=500).fit_transform(x)
    b=ad.AnnData(z,obs=a.obs.copy()); b.uns['representation']='ATAC TF-IDF nonnegative factor embedding'
    return emit(b,out,'embedding'),[]

def kmeans(req,d,out):
    from sklearn.cluster import KMeans
    a,x=d['matrix']; p=req['parameters']; labels=KMeans(n_clusters=p['n_clusters'],random_state=p['seed'],n_init=10).fit_predict(x)
    return emit(pd.DataFrame({'object_id':a.obs_names,'cluster':labels.astype(str)}),out,'clusters'),[]

def nearest_centroid(req,d,out):
    from sklearn.neighbors import NearestCentroid
    q,xq=d['query']; r,xr=d['reference']
    model=NearestCentroid().fit(xr,r.obs.label.astype(str)); labels=model.predict(xq)
    return emit(pd.DataFrame({'object_id':q.obs_names,'label':labels,'assignment_status':'assigned','score':[None]*q.n_obs,'score_kind':'not_available'}),out,'annotations'),[]

def nearest_neighbor(req,d,out):
    from sklearn.neighbors import KNeighborsClassifier
    q,xq=d['query']; r,xr=d['reference']
    model=KNeighborsClassifier(n_neighbors=1,algorithm='brute').fit(xr,r.obs.label.astype(str)); labels=model.predict(xq)
    return emit(pd.DataFrame({'object_id':q.obs_names,'label':labels,'assignment_status':'assigned','score':[None]*q.n_obs,'score_kind':'not_available'}),out,'annotations'),[]

def aggregate(req,d,out):
    a,x=d['matrix']; keys=list(zip(a.obs.sample_id.astype(str),a.obs.cell_type.astype(str)))
    groups=sorted(set(keys)); retained=[g for g in groups if keys.count(g)>=req['parameters']['min_cells']]
    require(retained,'E_EMPTY','All pseudobulk groups excluded')
    lookup={g:i for i,g in enumerate(retained)}; pairs=[(lookup[k],i) for i,k in enumerate(keys) if k in lookup]
    membership=sparse.csr_matrix((np.ones(len(pairs),dtype=np.int64),tuple(zip(*pairs))),shape=(len(retained),a.n_obs))
    y=membership@sparse.csr_matrix(x); rows=[]; mapping=[]
    for j,g in enumerate(retained):
        indexes=[i for i,k in enumerate(keys) if k==g]; first=a.obs.iloc[indexes[0]]
        oid=f'pb{j:06d}'; rows.append({'object_id':oid,'sample_id':g[0],'cell_type':g[1],'donor_id':str(first.donor_id),'condition':str(first.condition),'n_cells':len(indexes)})
        mapping.extend({'cell_id':str(a.obs_names[i]),'pseudobulk_id':oid} for i in indexes)
    b=ad.AnnData(y,obs=pd.DataFrame(rows).set_index('object_id'),var=a.var.copy()); b.layers['counts']=y.copy()
    b.uns['source_mapping']=pd.DataFrame(mapping); b.uns['excluded_cells']=[str(a.obs_names[i]) for i,k in enumerate(keys) if k not in lookup]
    b.uns['biopack']=dict(a.uns['biopack'],observation_unit='biological_sample',unit='molecule')
    return emit(b,out,'pseudobulk_counts'),[{'operation':'sum_raw_counts','groups':['sample_id','cell_type'],'min_cells':req['parameters']['min_cells']}]

def interval_union(req,d,out):
    rows=[]
    for row in d['peaks'].sort_values(['chrom','start','end','region_id']).itertuples():
        if rows and rows[-1][0]==row.chrom and row.start<rows[-1][2]:
            rows[-1][2]=max(rows[-1][2],row.end); rows[-1][4].append(row.region_id)
        else: rows.append([row.chrom,row.start,row.end,'',[row.region_id]])
    for row in rows:
        row[3]=f"{req['inputs']['peaks']['assembly']}:{row[0]}:{row[1]}-{row[2]}"; row[4]=','.join(sorted(row[4]))
    return emit(pd.DataFrame(rows),out,'regions'),[{'operation':'overlap_union','bookended_merge':False}]

def overlap_counts(d):
    f=d['fragments']; r=d['regions']; cells=d['cells']; lookup={c:i for i,c in enumerate(cells.object_id)}
    ii=[]; jj=[]; in_peak=np.zeros(len(f),dtype=bool)
    for j,reg in enumerate(r.itertuples()):
        mask=(f.chrom==reg.chrom)&(f.start<reg.end)&(f.end>reg.start)
        in_peak |= mask.to_numpy()
        ii.extend(lookup[c] for c in f.loc[mask,'barcode']); jj.extend([j]*int(mask.sum()))
    x=sparse.coo_matrix((np.ones(len(ii),dtype=np.int64),(ii,jj)),shape=(len(cells),len(r))).tocsr()
    return x,in_peak

def fragment_counts(req,d,out):
    x,_=overlap_counts(d); b=ad.AnnData(x,obs=d['cells'].set_index('object_id').copy(),var=d['regions'].set_index('region_id').copy()); b.layers['counts']=x.copy()
    b.uns['biopack']={'modality':'atac','scale':'raw_counts','unit':'fragment','observation_unit':'cell','assembly':req['inputs']['regions']['assembly'],'region_set_version':req['inputs']['regions']['region_set_version'],'coordinates':'0-based-half-open'}
    return emit(b,out,'region_counts'),[{'operation':'deduplicated_fragment_overlap','multiplicity_used':False,'multi_region_overlap':'count once in each overlapping region'}]

def atac_qc(req,d,out):
    _,mask=overlap_counts(d); f=d['fragments']; cells=d['cells']; p=req['parameters']
    total=f.groupby('barcode').size().reindex(cells.object_id,fill_value=0).to_numpy()
    numerator=f.loc[mask].groupby('barcode').size().reindex(cells.object_id,fill_value=0).to_numpy()
    frip=np.divide(numerator,total,out=np.zeros(len(total),dtype=float),where=total>0)
    return emit(pd.DataFrame({'object_id':cells.object_id,'n_fragments':total,'frip':frip,'keep':(total>=p['min_fragments'])&(frip>=p['min_frip'])}),out,'atac_quality'),[{'frip_numerator':'unique retained fragments overlapping at least one supplied peak','frip_denominator':'all retained fragments','zero_denominator_policy':'0 and fails min_fragments when >0','tss_enrichment':'not computed; no TSS input'}]

def deseq2(req,d,out):
    from pydeseq2.dds import DeseqDataSet
    from pydeseq2.ds import DeseqStats
    a,x=d['matrix']; p=req['parameters']; c=p['contrast']
    require(a.n_obs*a.n_vars<=20_000_000,'E_RESOURCE','PyDESeq2 dense conversion exceeds adapter limit')
    counts=pd.DataFrame(x.toarray() if sparse.issparse(x) else x,index=a.obs_names,columns=a.var_names).astype(int)
    dds=DeseqDataSet(counts=counts,metadata=a.obs,design='~condition',refit_cooks=True,n_cpus=req['execution']['cpus'])
    dds.deseq2(); ds=DeseqStats(dds,contrast=['condition',c['numerator'],c['denominator']],alpha=p['alpha'],n_cpus=req['execution']['cpus']); ds.summary()
    res=ds.results_df.reindex(a.var_names)
    frame=pd.DataFrame({'feature_id':a.var_names,'effect':res.log2FoldChange.to_numpy(),'effect_kind':'log2_fold_change','statistic':res.stat.to_numpy(),'pvalue':res.pvalue.to_numpy(),'padj':res.padj.to_numpy(),'test_status':np.where(res.padj.notna(),'tested','filtered_or_unestimable')})
    return emit(frame,out,'differential_features'),[{'design':'~condition','contrast':c,'correction':'BH over method eligible features','dense_conversion':'required by PyDESeq2; bounded to 20 million entries'}]

def ora(req,d,out):
    genes=set(d['genes'].feature_id); background=set(d['background'].feature_id); rows=[]
    for term,group in d['gene_sets'].groupby('term',sort=True):
        s=set(group.feature_id)&background
        if not s: continue
        overlap=genes&s; p=float(stats.hypergeom.sf(len(overlap)-1,len(background),len(s),len(genes)))
        rows.append({'term':term,'overlap':len(overlap),'set_size':len(s),'pvalue':p,'genes':','.join(sorted(overlap))})
    require(rows,'E_EMPTY','No gene sets intersect background')
    frame=pd.DataFrame(rows); frame['padj']=stats.false_discovery_control(frame.pvalue.to_numpy(),method='bh')
    return emit(frame,out,'enrichment'),[{'universe_size':len(background),'target_size':len(genes),'alternative':'upper_tail','correction':'BH all nonempty background-intersected sets'}]

def edger(req,d,out):
    import subprocess
    import tempfile
    from pathlib import Path
    a,x=d['matrix']; c=req['parameters']['contrast']
    require(a.n_obs*a.n_vars<=20_000_000,'E_RESOURCE','edgeR TSV conversion exceeds adapter limit')
    with tempfile.TemporaryDirectory(prefix='biopack-edger-') as temp:
        folder=Path(temp); counts=folder/'counts.tsv'; metadata=folder/'samples.tsv'; result=folder/'result.tsv'
        pd.DataFrame((x.toarray() if sparse.issparse(x) else x).T,index=a.var_names,columns=a.obs_names).to_csv(counts,sep='\t')
        a.obs.to_csv(metadata,sep='\t')
        proc=subprocess.run(['Rscript',str(Path(__file__).with_name('edger.R')),str(counts),str(metadata),c['numerator'],c['denominator'],str(result)],capture_output=True,text=True,check=True)
        print(proc.stdout); print(proc.stderr)
        frame=pd.read_csv(result,sep='\t').set_index('feature_id').reindex(a.var_names).reset_index(names='feature_id')
    return emit(frame,out,'differential_features'),[{'design':'~condition','normalization':'TMM','dispersion':'edgeR estimateDisp','test':'quasi-likelihood F test','contrast':c,'correction':'BH over all supplied features','R_versions':proc.stdout.strip()}]
