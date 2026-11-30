"""Full real-cohort reference annotation inputs; query labels kept outside mounts."""
import argparse
import json
from pathlib import Path
import hashlib
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.io import mmread

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        while b:=f.read(1024*1024):h.update(b)
    return h.hexdigest()

def write(p,d):Path(p).write_text(json.dumps(d,indent=2),encoding='utf-8')

LABELS={'alpha':'alpha','beta':'beta','gamma':'gamma','pp':'gamma','delta':'delta','epsilon':'epsilon',
        'acinar':'acinar','duct':'ductal','ductal':'ductal','endothelial':'endothelial',
        'mesenchymal':'stellate','activated_stellate':'stellate','quiescent_stellate':'stellate','PSC':'stellate',
        'macrophage':'immune','mast':'immune','t_cell':'immune','MHC class II':'immune','schwann':'schwann'}

def labels(values):
    # Unclassified/co-expression labels remain unavailable, not a fabricated class.
    return [LABELS.get(str(x).removesuffix(' cell'),'') for x in values]


def baron(source):
    xs=[];metas=[];genes=None
    for i in range(1,5):
        path=source/f'GSM{2230756+i}_human{i}_umifm_counts.csv.gz'
        frame=pd.read_csv(path,index_col=0);g=frame.columns[2:].astype(str).to_numpy()
        if genes is None:genes=g
        assert np.array_equal(g,genes) and frame.index.is_unique
        x=sparse.csr_matrix(frame.iloc[:,2:].to_numpy(dtype=np.int64));xs.append(x)
        metas.append(pd.DataFrame({'donor_id':f'GSM{2230756+i}','original_label':frame.assigned_cluster,
                                  'source_cell_id':frame.index,'sample_id':f'Baron_GSM{2230756+i}'},index=frame.index))
    return sparse.vstack(xs,format='csr'),genes,pd.concat(metas),{'scale':'raw UMI counts','source_files':{p.name:sha(p) for p in source.glob('GSM*.csv.gz')}}


def muraro(source):
    chunks=[];genes=[];cells=None
    for frame in pd.read_csv(source/'downloads-02/muraro-counts.tsv.gz',sep='\t',index_col=0,chunksize=256):
        if cells is None:cells=frame.columns.to_numpy()
        assert np.array_equal(cells,frame.columns)
        chunks.append(sparse.csr_matrix(frame.to_numpy(dtype=np.float64)));genes.extend(str(v).split('__')[0] for v in frame.index)
    meta=pd.read_csv(source/'metadata/cell-metadata.tsv',sep='\t',index_col=0,keep_default_na=False)
    assert np.array_equal(cells,meta.index)
    obs=pd.DataFrame({'donor_id':meta.donor,'original_label':meta.label,'source_cell_id':meta.index,
                      'sample_id':'Muraro_'+meta.donor},index=meta.index)
    return sparse.vstack(chunks,format='csr').T.tocsr(),np.array(genes),obs,{'scale':'Poisson-corrected transcript estimates; no rounding','source_sha256':sha(source/'downloads-02/muraro-counts.tsv.gz'),'annotation_sha256':sha(source/'metadata/cell-metadata.tsv')}


def seger(source):
    x=mmread(source/'counts.mtx').T.tocsr();genes=pd.read_csv(source/'features.tsv',sep='\t').feature_id.to_numpy(dtype=str)
    meta=pd.read_csv(source/'cells.tsv',sep='\t',index_col=0,keep_default_na=False)
    assert len(meta)==x.shape[0] and len(genes)==x.shape[1]
    assert np.array_equal(meta['Source Name'],meta.index)
    obs=pd.DataFrame({'donor_id':meta.individual,'original_label':meta['cell type'],'source_cell_id':meta.index,
                      'sample_id':'Segerstolpe_'+meta.individual,'source_quality':meta['single cell well quality']},index=meta.index)
    return x,genes,obs,{'scale':'raw read counts; not RPKM','export_sha256':sha(source.parent/'receipt.json'),'source_counts_sha256':json.loads((source.parent/'receipt.json').read_text())['source_files']['scRNAseq__segerstolpe-pancreas__2.0.0__counts.rds']}


def prepare_assay(x,genes,obs,origin):
    assert x.shape==(len(obs),len(genes)) and obs.index.is_unique
    assert np.isfinite(x.data).all() and (x.data>=0).all()
    unique=~pd.Index(genes).duplicated(keep=False);endogenous=~np.char.startswith(genes.astype(str),'ERCC-')
    keep_genes=unique & endogenous & (genes!='')
    discarded=genes[~keep_genes].tolist();x=x[:,keep_genes];genes=genes[keep_genes]
    totals=np.asarray(x.sum(axis=1)).ravel();detected=np.diff(x.indptr)
    keep=(totals>=1000)&(detected>=200)
    if 'source_quality' in obs:keep &= obs.source_quality.eq('OK').to_numpy()
    removed=obs.index[~keep].tolist();obs=obs.loc[keep].copy();x=x[keep].astype(np.float64)
    x=sparse.diags(10000/totals[keep])@x;x=x.tocsr();x.data=np.log1p(x.data);x.sort_indices()
    obs['canonical_label']=labels(obs.original_label)
    return x,genes,obs,{**origin,'source_cell_count':len(keep),'retained_cell_count':int(keep.sum()),'retained_gene_count':len(genes),'excluded_duplicate_or_empty_or_ercc_features':discarded,'excluded_cell_ids':removed,'qc':'library >=1000 and >=200 nonzero genes after unique-symbol/ERCC mapping; Segerstolpe also author well quality OK','normalization':'total 10000 then natural log1p; before feature intersection','query_labels_used_in_qc':False}


def main(root, muraro_source, output):
    output.mkdir(exist_ok=False);inputs=output/'method-inputs';inputs.mkdir();ev=output/'evaluator';ev.mkdir()
    b=prepare_assay(*baron(root/'downloads-02'));m=prepare_assay(*muraro(muraro_source));s=prepare_assay(*seger(root/'pancreas-export-03/segerstolpe'))
    refmask=b[2].donor_id.ne('GSM2230760').to_numpy() & b[2].canonical_label.ne('').to_numpy()
    ref=(b[0][refmask],b[1],b[2].loc[refmask]);qmask=b[2].donor_id.eq('GSM2230760').to_numpy()
    queries={'muraro_all_donors':m[:3],'segerstolpe_all_donors':s[:3],'baron_added_donor_4':(b[0][qmask],b[1],b[2].loc[qmask])}
    desc=dict(format='h5ad',semantic_type='rna_log_matrix',axis='observations_by_features',layer='X',modality='rna',scale='log1p_normalized',unit='log_expression',observation_unit='cell',species='Homo sapiens',feature_namespace='gene_symbol',feature_version='author_symbols_unique_only_v1',normalization='library_size_10000_natural_log1p_after_unique_gene_symbol_mapping')
    datasets=[];assets={};truth_index={}
    for name,(qx,qg,qo) in queries.items():
        folder=inputs/name;folder.mkdir();query_genes=set(qg);common=[g for g in ref[1] if g in query_genes]
        assert len(common)>10000
        matrices={};shape={}
        for role,x,genes,obs in [('query',qx,qg,qo),('reference',*ref)]:
            ix=pd.Index(genes).get_indexer(common);assert (ix>=0).all()
            public_obs=obs[['donor_id','source_cell_id','sample_id']].copy()
            if role=='reference':public_obs['label']=obs.canonical_label
            a=ad.AnnData(x[:,ix].copy(),obs=public_obs,var=pd.DataFrame({'gene_symbol':common},index=common))
            a.uns['biopack']={k:desc[k] for k in ('modality','scale','unit','observation_unit','species','feature_namespace','feature_version','normalization')}
            a.write_h5ad(folder/(role+'.h5ad'),compression='gzip');matrices[role]={**desc,'path':role+'.h5ad','sha256':sha(folder/(role+'.h5ad'))};shape[role]=list(a.shape)
        assert not set(qo.source_cell_id)&set(ref[2].source_cell_id)
        request=dict(protocol_version='1.0.0',contract_id='cell_annotation/reference_transfer@1.0.0',inputs=matrices,parameters={},execution=dict(seed=17,cpus=4,memory_mb=12288,timeout_seconds=3600,network=False))
        write(folder/'request.json',request)
        truth=pd.DataFrame({'object_id':qo.index,'donor_id':qo.donor_id,'label':qo.canonical_label,'original_label':qo.original_label})
        truth['label_status']=np.where(truth.label.ne(''),'available','unavailable')
        tpath=ev/(name+'.tsv');truth.to_csv(tpath,sep='\t',index=False);assets['truth_'+name]={'path':str(tpath),'sha256':sha(tpath)};truth_index[matrices['query']['sha256']]={'asset':'truth_'+name}
        datasets.append({'id':name,'request':str(folder/'request.json'),'shapes':shape,'labeled_query_count':int(truth.label.ne('').sum()),'unavailable_labels_not_fabricated':int(truth.label.eq('').sum()),'reference_gene_count_before_intersection':len(ref[1]),'intersected_genes':len(common),'query_gene_count_before_intersection':len(qg)})
        print(name,shape,'available labels',int(truth.label.ne('').sum()),flush=True)
    write(ev/'index.json',truth_index);assets['truth_index']={'path':str(ev/'index.json'),'sha256':sha(ev/'index.json')}
    write(output/'datasets.json',datasets);write(output/'metric-assets.json',assets)
    write(output/'preparation.json',dict(stage='pre_formal_data_preparation',script_sha256=sha(__file__),reference='complete eligible Baron donors 1-3',initial_queries=['complete eligible Muraro donors','complete eligible Segerstolpe donors'],added_query='complete eligible Baron donor 4; donor holdout, not a third independent study',label_map=LABELS,labels='author annotations; agreement is not absolute biological truth',primary_metric='macro-F1 over all source-labeled query cells, unassigned included; report unavailable-label fraction and assignment coverage over ALL query cells separately',genes='remove every ambiguous duplicated symbol, no arbitrary first occurrence; intersect each query feature identity with reference, no label-based selection',assays={'baron':b[3],'muraro':m[3],'segerstolpe':s[3]}))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--muraro',type=Path,required=True);p.add_argument('--output',type=Path,required=True);args=p.parse_args();main(args.root,args.muraro,args.output)
