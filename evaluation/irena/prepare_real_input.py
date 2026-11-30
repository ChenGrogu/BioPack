"""Fixed, label-free PBMC/chr20 subset for a development execution, not biological accuracy."""
from pathlib import Path
import gzip,shutil
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse,io
from biopack.common import sha256,write_json

root=Path(__file__).resolve().parents[2]
folder=root/'artifacts/irena-rna-only-plan'
out=folder/'real-input';out.mkdir(exist_ok=True)
a=ad.read_h5ad(root/'examples/data/real/pbmc3k_raw.h5ad')
annotations=pd.read_csv(folder/'resource-tables/hg38_gene_tss.tsv',sep='\t')
annotations['feature_id']=annotations.genes.str.split('.').str[0]
eligible=annotations.loc[annotations.V1=='chr20','feature_id']
counts=sparse.csr_matrix(a.X[:256])
selected=a.var.ENSEMBL.isin(eligible).to_numpy()&(np.asarray((counts>0).sum(axis=0)).ravel()>=5)
features=a.var.loc[selected].copy();features['feature_id']=features.ENSEMBL
assert features.feature_id.is_unique
totals=np.asarray(counts.sum(axis=1)).ravel()
normalized=sparse.diags(10000/totals)@counts;normalized.data=np.log1p(normalized.data)
b=ad.AnnData(counts[:,selected].copy(),obs=a.obs.iloc[:256].copy(),var=features)
b.var_names=features.feature_id;b.obs['sample_id']='pbmc3k_donor_1'
b.layers['counts']=b.X.copy();b.layers['normalized']=sparse.csr_matrix(normalized[:,selected])
b.obs['normalization_library_size_full_transcriptome']=totals
b.uns['biopack']={'modality':'rna','scale':'raw_counts','unit':'molecules','observation_unit':'cell','species':'Homo sapiens','feature_namespace':'ensembl_gene','feature_version':'unversioned_ids_from_pbmc3k','normalization':'none'}
b.write_h5ad(out/'pbmc_chr20.h5ad')
io.mmwrite(out/'counts.mtx',b.X.T);io.mmwrite(out/'normalized.mtx',b.layers['normalized'].T)
pd.DataFrame({'object_id':b.obs_names}).to_csv(out/'cells.tsv',sep='\t',index=False)
features[['feature_id','SYMBOL']].to_csv(out/'genes.tsv',sep='\t',index=False)
t=annotations.set_index('feature_id').loc[b.var_names].reset_index()
assert t.feature_id.is_unique and (t.V1=='chr20').all()
t.to_csv(out/'gene_annotation.tsv',sep='\t',index=False)
with gzip.open(folder/'downloads/chr20.fa.gz','rb') as src,(out/'chr20.fa').open('wb') as dst:shutil.copyfileobj(src,dst)
write_json(out/'provenance.json',{'source':'https://zenodo.org/records/3948150/files/pbmc3k_raw.h5ad?download=1','source_sha256':sha256(root/'examples/data/real/pbmc3k_raw.h5ad'),'input_sha256':sha256(out/'pbmc_chr20.h5ad'),'shape':list(b.shape),'selection':'First 256 original cells; genes annotated on hg38 chr20 in pinned upstream asset and nonzero in at least 5 selected cells; no labels used','normalization':'Natural log1p of 10000-scaled original whole-transcriptome library counts, before gene subset','gene_id_mapping':'Source var.ENSEMBL replaces source symbol row index; uniqueness checked; annotation version suffix removed for matching and preserved in genes column','reference_subset':'UCSC hg38 chr20; complete chr20 sequence, other chromosomes excluded','limits':['Development execution only','Not the inaccessible Google Drive IReNA tutorial dataset','Single donor PBMC; inferred pseudotime does not establish a developmental lineage','No complete-genome performance or biological-accuracy claim']})
print(b.shape)
