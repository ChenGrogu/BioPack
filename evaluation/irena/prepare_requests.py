from pathlib import Path
import anndata as ad
import numpy as np
import pandas as pd
import yaml
from biopack.common import read_json,write_json,sha256
root=Path(__file__).resolve().parents[2];folder=root/'examples/irena';folder.mkdir(exist_ok=True)
src=root/'artifacts/irena-rna-only-plan';raw=ad.read_h5ad(src/'real-input/pbmc_chr20.h5ad')
raw.uns['biopack']['unit']='molecule'
raw.var['gene_symbol']=raw.var.SYMBOL
raw.write_h5ad(folder/'counts.h5ad')
norm=raw.copy();norm.X=norm.layers['normalized'].copy()
norm.uns['biopack'].update(scale='log1p_normalized',unit='log_expression',normalization='log1p_total_10000_before_chr20_subset')
norm.write_h5ad(folder/'normalized.h5ad')
ptime=raw.copy();obs=pd.read_csv(src/'direct-attempt-2/cells.tsv',sep='\t',index_col=0)
ptime.obs['Pseudotime']=obs.loc[ptime.obs_names,'Pseudotime'].to_numpy();ptime.write_h5ad(folder/'pseudotime-fixture.h5ad')
mods=pd.read_csv(src/'direct-attempt-2/modules.tsv',sep='\t',index_col=0).loc[raw.var_names]
columns=[c for c in mods if c!='KmeansGroup']
profiles=ad.AnnData(mods[columns].to_numpy().T,obs=pd.DataFrame(index=columns),var=raw.var.copy());profiles.var['module_id']=mods.KmeansGroup.astype(str).to_numpy();profiles.uns['semantic_type']='pseudotime_binned_expression_profiles';profiles.write_h5ad(folder/'profiles-fixture.h5ad')
annotations=pd.read_csv(src/'resource-tables/human_motif_annotations.tsv',sep='\t')
tfs=set(';'.join(annotations.EnsemblID.fillna('')).split(';'))&set(raw.var_names)
pd.DataFrame({'feature_id':sorted(tfs)}).to_csv(folder/'tfs.tsv',sep='\t',index=False)
regions=pd.read_csv(src/'direct-attempt-2/motif_regions.tsv',sep='\t').rename(columns={'genes':'feature_id','chr':'chrom'});regions.start-=1;regions.to_csv(folder/'regions.tsv',sep='\t',index=False)
edges=pd.read_csv(src/'direct-attempt-2/candidate_edges.tsv',sep='\t').rename(columns={'TF':'tf_id','Target':'target_id','Weight':'score'})
edges=edges.sort_values(['score','tf_id','target_id'],ascending=[False,True,True]);edges['score_kind']='GENIE3_importance';edges['effect_sign']='';edges['rank']=range(1,len(edges)+1)
edges[['tf_id','target_id','score','score_kind','rank','effect_sign']].to_csv(folder/'network-fixture.tsv',sep='\t',index=False)
def desc(name,semantic,fmt,extra=None):return {'path':name,'sha256':sha256(folder/name),'format':fmt,'semantic_type':semantic,**(extra or {})}
def matrix(name,a,semantic):return desc(name,semantic,'h5ad',{**dict(a.uns['biopack']),'axis':'observations_by_features','layer':'X'})
c=matrix('counts.h5ad',raw,'rna_count_matrix');n=matrix('normalized.h5ad',norm,'rna_log_matrix');p=matrix('pseudotime-fixture.h5ad',ptime,'rna_count_matrix')
net=desc('network-fixture.tsv','network','tsv');pro=desc('profiles-fixture.h5ad','pseudotime_binned_expression_profiles','h5ad')
regions=desc('regions.tsv','gene_linked_intervals','tsv',{'species':'Homo sapiens','assembly':'GRCh38','feature_namespace':'ensembl_gene','coordinates':'0_based_half_open'})
t=desc('tfs.tsv','gene_features','tsv',{k:raw.uns['biopack'][k] for k in ('species','feature_namespace','feature_version')})
stages=[('trajectory','trajectory_inference/rna_counts_unrooted@0.1.0',{'matrix':c},{}),('modules','gene_module_detection/pseudotime_binned_expression@0.1.0',{'matrix':n,'pseudotime':p},{'n_bins':20,'n_modules':4}),('grn','grn_inference/expression_tf_targets@1.0.0',{'matrix':n,'tfs':t},{}),('refinement','grn_refinement/region_motif_filter@0.1.0',{'network':net,'regions':regions},{'motif_p_value':5e-5}),('module_network','regulatory_module_analysis/signed_tf_targets@0.1.0',{'network':net,'profiles':pro},{'minimum_edge_score':0.0002,'tf_log_fdr':2,'module_fdr':0.05})]
connections={'modules':{'pseudotime':{'from':'trajectory'}},'refinement':{'network':{'from':'grn'}},'module_network':{'network':{'from':'refinement'},'profiles':{'from':'modules'}}}
nodes=[]
for stage,cid,inputs,parameters in stages:
    request={'protocol_version':'1.0.0','contract_id':cid,'inputs':inputs,'parameters':parameters,'execution':{'seed':20261123,'timeout_seconds':900,'cpus':2,'memory_mb':4096,'network':False}}
    write_json(folder/(stage+'.json'),request)
    nodes.append({'id':stage,'tool':'irena-'+cid.split('/')[0].replace('_','-'),'request':stage+'.json','connections':connections.get(stage,{})})
(folder/'workflow.yaml').write_text(yaml.safe_dump({'nodes':nodes},sort_keys=False),encoding='utf-8')
write_json(folder/'provenance.json',{'data':read_json(src/'real-input/provenance.json'),'fixture_origin':'Direct original-function container run, including known full-expression-input module-table issue; that malformed table is NOT used as a positive fixture','regions':'Exact original get_tss_region output converted from 1-based closed to 0-based half-open; preserve original negative-strand window convention without claiming biological promoter correctness','scope':'Developer example with full chr20 reference, not full-genome or paper-dataset validation'})
print({'requests':len(stages),'shape':list(raw.shape),'tfs':len(tfs),'workflow':str(folder/'workflow.yaml')})
