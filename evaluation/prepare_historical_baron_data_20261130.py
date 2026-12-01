"""Format conversion of every deposited Baron human cell, run in a container."""
import json,hashlib,argparse
from pathlib import Path
import pandas as pd
import numpy as np
from scipy import sparse
import anndata as ad

def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        while b:=f.read(1024*1024):h.update(b)
    return h.hexdigest()

def main():
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();a.output.mkdir(exist_ok=True)
    matrices=[];tables=[];genes=None;receipts=[]
    for index in range(4):
        accession='GSM'+str(2230757+index);name=f'{accession}_human{index+1}_umifm_counts.csv.gz';file=a.source/name;chunks=[];metadata=[]
        for df in pd.read_csv(file,index_col=0,chunksize=128):
            assert list(df.columns[:2])==['barcode','assigned_cluster']
            if genes is None:genes=list(df.columns[2:])
            assert list(df.columns[2:])==genes
            x=df.iloc[:,2:].to_numpy(dtype=np.int64);assert (x>=0).all();chunks.append(sparse.csr_matrix(x))
            obs=pd.DataFrame(index=df.index.astype(str));obs['source_barcode']=df.barcode.astype(str);obs['CellType']=df.assigned_cluster.astype(str);obs['donor_id']=f'human{index+1}';obs['sample_id']=obs.donor_id;obs['batch']=[x.split('.')[0] for x in obs.index];metadata.append(obs)
        x=sparse.vstack(chunks,format='csr');obs=pd.concat(metadata);matrices.append(x);tables.append(obs);receipts.append(dict(file=name,sha256=sha(file),cells=x.shape[0],library_batches=obs.batch.unique().tolist()))
    obs=pd.concat(tables);x=sparse.vstack(matrices,format='csr');assert obs.index.is_unique and len(set(genes))==len(genes)
    obj=ad.AnnData(X=None,obs=obs,var=pd.DataFrame(index=genes));obj.layers['counts']=x
    meta=dict(modality='rna',scale='raw_counts',unit='molecule',observation_unit='cell',species='Homo sapiens',feature_namespace='gene_symbol',feature_version='Baron2016_GEO_deposited_UMI_table',normalization='none')
    obj.uns['biopack']=meta;obj.write_h5ad(a.output/'counts.h5ad',compression='gzip')
    descriptor=dict(meta,path='counts.h5ad',format='h5ad',semantic_type='rna_count_matrix',axis='observations_by_features',layer='counts',sha256=sha(a.output/'counts.h5ad'))
    report=dict(status='format_conversion_only',shape=list(obj.shape),donors=obs.donor_id.nunique(),technical_libraries=obs.batch.nunique(),inputs=receipts,descriptor=descriptor,
        conversion='All deposited human cells and genes. Integer UMI counts unchanged. Library batch from original ID prefix before dot as notebook. Original assigned_cluster retained as CellType; no generated or paper-manual labels.',
        limitation='Paper notebook displays8569x77842 input; deposited GEO UMI table has20125 symbols. This is the same full public cohort with declared feature-representation difference, not byte-identical author input or recovered author output.')
    (a.output/'preparation.json').write_text(json.dumps(report,indent=2)+'\n');print(report['shape'],flush=True)

if __name__=='__main__':main()
