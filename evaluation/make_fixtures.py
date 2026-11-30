"""Synthetic fixtures are exclusively structural/semantic test data."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import numpy as np
import pandas as pd
from scipy import sparse
import anndata as ad
from biopack.common import ROOT,write_json,sha256,read_json

def matrix_file(folder,name,values,modality='rna',scale='raw_counts',unit='molecule',obs=None,var=None):
    obs=obs if obs is not None else pd.DataFrame({'sample_id':['s1']*len(values)},index=[f'c{i}' for i in range(len(values))])
    var=var if var is not None else pd.DataFrame(index=[f'g{i}' for i in range(np.shape(values)[1])])
    meta={'modality':modality,'scale':scale,'unit':unit,'observation_unit':'cell','species':'Homo sapiens','feature_namespace':'symbol' if modality=='rna' else 'region_id','feature_version':'fixture-v1','normalization':'none' if scale=='raw_counts' else 'fixture-explicit-v1'}
    if modality=='atac': meta.update(assembly='GRCh38',coordinates='0-based-half-open',region_set_version='fixture-v1')
    a=ad.AnnData(sparse.csr_matrix(values),obs=obs,var=var); a.uns['biopack']=meta
    layer='counts' if scale=='raw_counts' else 'X'
    if layer=='counts': a.layers[layer]=a.X.copy()
    path=folder/f'{name}.h5ad'; a.write_h5ad(path)
    return {'path':path.name,'format':'h5ad','sha256':sha256(path),'semantic_type':{'rna':'rna_count_matrix' if scale=='raw_counts' else 'rna_log_matrix','atac':'atac_count_matrix' if scale=='raw_counts' else 'atac_tfidf_matrix','derived':'embedding'}[modality],'axis':'observations_by_features','layer':layer,**meta}

def request(cid,inputs,parameters):
    return {'protocol_version':'1.0.0','contract_id':cid+'@1.0.0','inputs':inputs,'parameters':parameters,'execution':{'seed':17,'cpus':1,'memory_mb':2048,'timeout_seconds':180,'network':False}}

def main():
    folder=ROOT/'examples/fixtures'; folder.mkdir(parents=True,exist_ok=True)
    rng=np.random.default_rng(17); values=rng.poisson(3,(12,16))
    obs=pd.DataFrame({'sample_id':[f's{i//3}' for i in range(12)],'donor_id':[f'd{i//3}' for i in range(12)],'cell_type':['T','T','B']*4,'condition':['A']*6+['B']*6},index=[f'c{i}' for i in range(12)])
    raw=matrix_file(folder,'rna',values,obs=obs)
    log=matrix_file(folder,'rna-log',np.log1p(values/values.sum(1)[:,None]*10000),scale='log1p_normalized',unit='log_expression',obs=obs)
    var=pd.DataFrame({'chrom':['chr1']*16,'start':np.arange(16)*100,'end':np.arange(16)*100+80},index=[f'r{i}' for i in range(16)])
    atac=matrix_file(folder,'atac',values,modality='atac',unit='fragment',obs=obs,var=var)
    tfidf=matrix_file(folder,'atac-tfidf',values/values.sum(1)[:,None]*np.log1p(12/(values>0).sum(0)),modality='atac',scale='tfidf',unit='tfidf',obs=obs,var=var)
    embedding=matrix_file(folder,'embedding',rng.normal(size=(12,4)),modality='derived',scale='embedding',unit='dimensionless',obs=obs)
    refobs=obs.copy(); refobs['label']=['T']*6+['B']*6
    ref=matrix_file(folder,'reference',np.log1p(values/values.sum(1)[:,None]*10000),scale='log1p_normalized',unit='log_expression',obs=refobs)
    def text_file(name,text,kind,fmt='tsv',**meta):
        path=folder/name; path.write_text(text,encoding='utf-8'); return {'path':name,'format':fmt,'semantic_type':kind,'sha256':sha256(path),**meta}
    regions=text_file('regions.bed','chr1\t0\t80\tr0\nchr1\t100\t180\tr1\nchr1\t160\t220\tr2\n','genomic_intervals','bed',assembly='GRCh38',coordinates='0-based-half-open',chromosome_style='chr',region_set_version='fixture-v1')
    cells=text_file('cells.tsv','object_id\tsample_id\tbarcode_namespace\nc0\ts1\tfixture\nc1\ts1\tfixture\n','cell_metadata')
    fragments=text_file('fragments.tsv','chr1\t10\t50\tc0\t2\nchr1\t60\t120\tc1\t1\nchr1\t150\t190\tc0\t1\nchr1\t250\t280\tc1\t1\n','atac_fragments',assembly='GRCh38',coordinates='0-based-half-open',chromosome_style='chr',barcode_namespace='fixture',sorted=True,index=None,duplicates='collapsed',tn5_shift='applied')
    pairs=text_file('pairs.tsv','rna_id\tatac_id\tsample_id\n'+''.join(f'c{i}\tc{i}\ts{i//3}\n' for i in range(12)),'paired_modalities',pairing='user_declared',source='synthetic-fixture')
    gene_meta={'species':'Homo sapiens','feature_namespace':'symbol','feature_version':'fixture-v1'}
    genes=text_file('genes.tsv','feature_id\ng1\ng2\n','gene_features',**gene_meta)
    background=text_file('background.tsv','feature_id\n'+''.join(f'g{i}\n' for i in range(16)),'gene_features',**gene_meta)
    sets=text_file('gene-sets.tsv','term\tfeature_id\nset1\tg1\nset1\tg2\nset2\tg3\nset2\tg4\n','gene_sets',**gene_meta)
    configs=[('qc','cell_qc/rna_counts',{'matrix':raw},{'min_counts':1,'min_genes':1}),('normalize','expression_normalization/library_log1p',{'matrix':raw},{'target_sum':10000}),('hvg','feature_selection/rna_log_hvg',{'matrix':log},{'n_features':6}),('tfidf','accessibility_normalization/tfidf',{'matrix':atac},{}),('embedding','dimensionality_reduction/atac_tfidf_embedding',{'matrix':tfidf},{'n_components':3,'seed':17}),('cluster','cell_clustering/embedding_partition',{'matrix':embedding},{'n_clusters':2,'seed':17}),('annotation','cell_annotation/reference_transfer',{'query':log,'reference':ref},{}),('pseudobulk','pseudobulk_aggregation/rna_counts',{'matrix':raw},{'min_cells':1}),('regions','region_quantification/scatac_fragment_counts',{'fragments':fragments,'regions':regions,'cells':cells},{}),('atac-qc','atac_qc/fragment_peak_qc',{'fragments':fragments,'regions':regions,'cells':cells},{'min_fragments':1,'min_frip':0.1}),('union','peak_set_construction/interval_union',{'peaks':regions},{}),('paired','multimodal_integration/paired_rna_atac',{'rna':raw,'atac':atac,'pairs':pairs},{'n_components':3,'seed':17}),('ora','functional_enrichment/overrepresentation',{'genes':genes,'background':background,'gene_sets':sets},{})]
    for name,cid,inputs,parameters in configs:
        req=request(cid,inputs,parameters); write_json(folder/f'{name}.json',req)
        bad=__import__('copy').deepcopy(req); next(iter(bad['inputs'].values()))['sha256']='0'*64; write_json(folder/f'{name}.invalid.json',bad)
        sp=ROOT/'task_specs'/cid/'spec.json'; spec=read_json(sp)
        spec['examples']=[{'path':f'examples/fixtures/{name}.json','expected':'passed','data':'synthetic'},{'path':f'examples/fixtures/{name}.invalid.json','expected':'E_CHECKSUM','data':'synthetic'}]; write_json(sp,spec)
    write_json(folder/'DATA_ORIGIN.json',{'kind':'synthetic','seed':17,'purpose':'structure, semantics, boundary and deterministic regression only; not real-data acceptance'})
if __name__=='__main__': main()
