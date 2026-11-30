"""Container-only deterministic public ATAC subset preparation; no label selection."""
import hashlib
import json
from pathlib import Path
import re

import anndata as ad
import h5py
import numpy as np
import pandas as pd
from scipy import sparse

def digest(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        while block:=f.read(1024*1024):h.update(block)
    return h.hexdigest()

output=Path('/prepared')
for name,species in [('atac_pbmc_500_nextgem','Homo sapiens'),('atac_v1_adult_brain_fresh_5k','Mus musculus')]:
    path=Path('/downloads')/(name+'-1.1.0.h5')
    with h5py.File(path) as f:
        g=f['matrix']; assert str(f.attrs['software_version'])=='1.1.0'
        x=sparse.csc_matrix((g['data'][:],g['indices'][:],g['indptr'][:]),shape=tuple(g['shape'][:])).T.tocsr()
        barcodes=[v.decode() for v in g['barcodes'][:]]
        features=[v.decode() for v in g['features/id'][:]]
        assemblies={v.decode() for v in g['features/genome'][:]}; assert len(assemblies)==1
        assembly=assemblies.pop()
        assert {v.decode() for v in g['features/feature_type'][:]}=={'Peaks'}
    source_shape=list(x.shape)
    # Fixed random cell sample followed by most frequent nonzero regions; ties by source order.
    cells=np.sort(np.random.default_rng(1729).choice(x.shape[0],128,replace=False))
    x=x[cells]; totals=np.asarray(x.sum(axis=0)).ravel()
    selected=np.sort(np.argsort(-totals,kind='stable')[:4000])
    assert (totals[selected]>0).all()
    x=x[:,selected].tocsr(); assert (np.asarray(x.sum(axis=1)).ravel()>0).all()
    features=[features[i] for i in selected]
    coord=[re.fullmatch(r'([^:]+):(\d+)-(\d+)',v).groups() for v in features]
    var=pd.DataFrame({'chrom':[v[0] for v in coord], 'start':[int(v[1]) for v in coord],
                      'end':[int(v[2]) for v in coord]},index=[assembly+':'+v for v in features])
    var['region_id']=var.index
    rows=[[str(i),str(r.chrom),int(r.start),int(r.end)] for i,r in var.iterrows()]
    region_hash=hashlib.sha256(json.dumps({'assembly':assembly,'coordinates':'0-based-half-open','regions':rows},
                                  ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    obs=pd.DataFrame({'sample_id':name,'original_barcode':[barcodes[i] for i in cells]},
                     index=[name+':'+barcodes[i] for i in cells])
    meta={'semantic_type':'atac_insertion_counts','modality':'atac','scale':'raw_counts','unit':'insertion',
          'observation_unit':'cell','axis':'observations_by_features','species':species,
          'feature_namespace':'assembly:chrom:start-end','feature_version':'10x-1.1.0-subset-v1','normalization':'none',
          'assembly':assembly,'region_set_version':name+'-1.1.0-top4000-v1','coordinates':'0-based-half-open',
          'region_set_sha256':region_hash,'chromosome_style':'chr','source_sha256':digest(path),
          'producer':'cellranger-atac','producer_version':'1.1.0','evidence_kind':'measured',
          'counting_rule':'deduplicated_fragment_ends_in_regions'}
    a=ad.AnnData(x,obs=obs,var=var,uns={'biopack':meta})
    dest=output/name;dest.mkdir()
    a.write_h5ad(dest/'counts.h5ad',compression='gzip')
    req={'protocol_version':'1.0.0','contract_id':'dimensionality_reduction/atac_insertion_embedding@1.0.0',
         'inputs':{'matrix':{'path':'counts.h5ad','format':'h5ad','sha256':digest(dest/'counts.h5ad'),'layer':'X',**meta}},
         'parameters':{'n_components':10},'execution':{'seed':17,'timeout_seconds':300,'cpus':2,'memory_mb':3072,'network':False}}
    (dest/'request.json').write_text(json.dumps(req,indent=2))
    receipt={'source_file':str(path),'source_sha256':digest(path),'source_shape':source_shape,
             'result_shape':list(a.shape),'nnz':int(x.nnz),'sampling_seed':1729,
             'sampling':'128 random cells without replacement; top 4000 region totals in these cells; stable ties; source order retained',
             'cell_source_indices':cells.tolist(),'region_source_indices':selected.tolist(),
             'labels_used':False,'no_biological_replicate_claim':True,'matrix_sha256':digest(dest/'counts.h5ad'),
             'region_set_sha256':region_hash,'upstream_semantics':'declared from 10x documentation, not rederived from fragments'}
    (output/(name+'-preparation.json')).write_text(json.dumps(receipt,indent=2))
    print(name,a.shape,x.nnz,flush=True)
