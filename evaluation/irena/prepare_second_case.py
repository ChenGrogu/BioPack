from pathlib import Path
import shutil
import anndata as ad
import pandas as pd
from scipy import io,sparse
from biopack.common import read_json,write_json,sha256
root=Path(__file__).resolve().parents[2];base=root/'examples/irena';out=base/'case2';out.mkdir(exist_ok=True)
for p in base.glob('*'):
    if p.is_file():shutil.copyfile(p,out/p.name)
for name in ('counts.h5ad','normalized.h5ad','pseudotime-fixture.h5ad'):
    a=ad.read_h5ad(base/name)[-192:].copy();a.write_h5ad(out/name)
for p in out.glob('*.json'):
    req=read_json(p)
    if 'contract_id' not in req:continue
    for desc in req['inputs'].values():desc['sha256']=sha256(out/desc['path'])
    write_json(p,req)
reference=root/'artifacts/irena-reference-input-02';reference.mkdir(exist_ok=True)
raw=ad.read_h5ad(out/'counts.h5ad');norm=ad.read_h5ad(out/'normalized.h5ad')
io.mmwrite(reference/'counts.mtx',sparse.csr_matrix(raw.X).T);io.mmwrite(reference/'normalized.mtx',sparse.csr_matrix(norm.X).T)
pd.DataFrame({'object_id':raw.obs_names}).to_csv(reference/'cells.tsv',sep='\t',index=False)
pd.DataFrame({'feature_id':raw.var_names,'SYMBOL':raw.var.gene_symbol}).to_csv(reference/'genes.tsv',sep='\t',index=False)
for name in ('gene_annotation.tsv','chr20.fa'):shutil.copyfile(root/'artifacts/irena-rna-only-plan/real-input'/name,reference/name)
write_json(out/'case.json',{'selection':'Last 192 cells of fixed first-256-cell dataset; genes unchanged','counts_sha256':sha256(out/'counts.h5ad'),'normalized_sha256':sha256(out/'normalized.h5ad'),'case_selected_before_execution':True})
print(raw.shape)
