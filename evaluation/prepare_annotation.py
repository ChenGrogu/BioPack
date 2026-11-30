"""Known real processed PBMC expression, distinct reference/query cells; no accuracy claim."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import scanpy as sc
import anndata as ad
from biopack.common import ROOT,write_json,sha256
from evaluation.fetch_real_data import descriptor
from evaluation.make_fixtures import request

def main():
    folder=ROOT/'examples/data/real'; folder.mkdir(parents=True,exist_ok=True)
    source=sc.datasets.pbmc68k_reduced()
    meta={'modality':'rna','scale':'log1p_normalized','unit':'log_expression','observation_unit':'cell','species':'Homo sapiens','feature_namespace':'symbol','feature_version':'scanpy-pbmc68k-reduced-1.11.2','normalization':'upstream_pbmc68k_raw_log_expression'}
    inputs={}
    for name,indices in [('reference',range(0,350)),('query',range(350,450))]:
        # raw.X contains the upstream normalized/log expression; X is scaled and has negatives.
        a=ad.AnnData(source.raw.X[list(indices)].copy(),obs=source.obs.iloc[list(indices)].copy(),var=source.raw.var.copy())
        a.obs['sample_id']='pbmc68k'; a.obs['label']=a.obs.bulk_labels.astype(str)
        if name=='query': del a.obs['label']
        a.uns['biopack']=meta; path=folder/f'pbmc68k-{name}.h5ad'; a.write_h5ad(path)
        inputs[name]=descriptor(path,'rna_log_matrix',meta,layer='X')
    write_json(folder/'annotation.json',request('cell_annotation/reference_transfer',inputs,{}))
    write_json(folder/'annotation-data-provenance.json',{'source':'scanpy.datasets.pbmc68k_reduced','package_version':sc.__version__,'source_url':'https://scanpy.readthedocs.io/en/1.11.x/generated/scanpy.datasets.pbmc68k_reduced.html','selection':'reference rows 0:350; query rows 350:450; all raw features; raw.X explicitly selected','label_origin':'bulk_labels supplied by upstream; not independently reviewed ground truth','evaluation_claim':'execution and same-request substitution only; no label accuracy benchmark','assets':{'reference_sha256':inputs['reference']['sha256']}})
if __name__=='__main__': main()
