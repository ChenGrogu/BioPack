"""All published 10,246 PBMC ATAC nuclei; no random or top-feature truncation."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import anndata as ad
import h5py
import numpy as np
import pandas as pd
from scipy import sparse


def sha(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as f:
        while b:=f.read(8*1024**2): h.update(b)
    return h.hexdigest()


def main(source,out):
    out.mkdir(exist_ok=False);name='10k_pbmc_ATACv2_nextgem_Chromium_Controller';source_sha=sha(source/'matrix.h5')
    receipt=json.loads((source/'download.json').read_text());assert any(r.get('sha256')==source_sha and r['status']=='passed' for r in receipt['runs'])
    with h5py.File(source/'matrix.h5') as f:
        assert f.attrs['software_version']=='cellranger-atac-2.1.0'
        m=f['matrix'];features=m['features'];decode=lambda x:[i.decode() for i in x]
        assert set(decode(features['genome'][:]))=={'GRCh38'}
        peaks=np.array(decode(features['id'][:]));barcodes=np.array(decode(m['barcodes'][:]))
        x=sparse.csc_matrix((m['data'][:],m['indices'][:],m['indptr'][:]),shape=tuple(m['shape'][:])).T.tocsr()
    assert x.shape==(10246,165434) and len(set(barcodes))==len(barcodes) and len(set(peaks))==len(peaks)
    assert np.isfinite(x.data).all() and (x.data>=0).all() and (x.data==np.floor(x.data)).all()
    primary=np.array([bool(re.fullmatch(r'chr(?:[1-9]|1[0-9]|2[0-2]|X|Y):[0-9]+-[0-9]+',p)) for p in peaks])
    nonzero=np.asarray(x.sum(axis=0)).ravel()>0;keep=primary & nonzero
    pd.DataFrame({'source_region':peaks[~keep],'reason':np.where(~primary[~keep],'nonprimary_nuclear_contig','zero_observed_count')}).to_csv(out/'excluded_regions.tsv',sep='\t',index=False)
    x=x[:,keep].copy();peaks=peaks[keep]
    assert (np.asarray(x.sum(axis=1)).ravel()>0).all(),'Never silently remove a published called nucleus'
    objects=[name+':'+b for b in barcodes]
    obs=pd.DataFrame({'sample_id':name,'capture_id':name,'source_cell_id':objects,'source_barcode':barcodes},index=objects)
    coords=[]
    for p in peaks:
        match=re.fullmatch(r'(chr[^:]+):(\d+)-(\d+)',p);coords.append((match[1],int(match[2]),int(match[3])))
    ids=['GRCh38:'+p for p in peaks];var=pd.DataFrame(coords,columns=['chrom','start','end'],index=ids);var['region_id']=ids
    rows=[[i,str(v.chrom),int(v.start),int(v.end)] for i,v in var.iterrows()]
    region_sha=hashlib.sha256(json.dumps(dict(assembly='GRCh38',coordinates='0-based-half-open',regions=rows),ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    x.data[:]=1
    meta=dict(semantic_type='atac_region_presence',modality='atac',scale='binary',observation_unit='cell',unit='region_presence',axis='observations_by_features',
        species='Homo sapiens',feature_namespace='assembly:chrom:start-end',feature_version=source_sha,normalization='none',assembly='GRCh38',region_set_version=source_sha,
        coordinates='0-based-half-open',counting_rule='region_has_at_least_one_observed_count',evidence_kind='measured',region_set_sha256=region_sha,source_sha256=source_sha,
        producer='Cell Ranger ATAC',producer_version='2.1.0',chromosome_style='chr',source_counting_unit='insertion',binarization='observed_count_greater_than_zero')
    a=ad.AnnData(x,obs=obs,var=var);a.uns['biopack']=meta;a.write_h5ad(out/'atac_binary.h5ad',compression='gzip')
    req=dict(protocol_version='1.0.0',contract_id='dimensionality_reduction/atac_binary_embedding@1.0.0',
        inputs={'matrix':dict(meta,path='atac_binary.h5ad',format='h5ad',layer='X',sha256=sha(out/'atac_binary.h5ad'))},
        parameters={'n_components':30},execution=dict(seed=17,cpus=4,memory_mb=12288,timeout_seconds=3600,network=False))
    (out/'request.json').write_text(json.dumps(req,indent=2))
    (out/'preparation.json').write_text(json.dumps(dict(dataset=name,source_sha256=source_sha,initial_shape=[10246,165434],retained_shape=list(a.shape),
        source_version='Cell Ranger ATAC 2.1.0, directly verified HDF5 header',source_reference='GRCh38',
        preprocessing='All source-called nuclei and all nonzero primary nuclear regions; binary is measured cut-site count >0; no random sample or top-feature subset',
        source_unit_basis='https://www.10xgenomics.com/support/software/cell-ranger-atac/latest/analysis/outputs/feature-barcode-matrices',
        unit_documentation_limit='Accessible official current documentation defines cut-site counts; historical 2.1 documentation fetch was rate-limited, retained separately',
        population='One published healthy donor capture; independence from other captures does not establish distinct human donor identity',
        biological_truth_labels=None,script_sha256=sha(__file__),request_sha256=sha(out/'request.json'),matrix_sha256=sha(out/'atac_binary.h5ad')),indent=2))
    print(a.shape,flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--source',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args();main(a.source,a.output)
