"""Small synthetic structure examples, never scientific performance evidence."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from biopack.atac_representation import region_digest
from biopack.common import ROOT,sha256,write_json

def make_example(folder):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    var=pd.DataFrame({'chrom':['chr1']*8,'start':np.arange(8)*100,'end':np.arange(8)*100+50})
    var.index=[f'test-build:chr1:{r.start}-{r.end}' for _,r in var.iterrows()];var['region_id']=var.index
    obs=pd.DataFrame({'sample_id':['sample-1']*6},index=[f'c{i}' for i in range(6)])
    x=sparse.csr_matrix(np.random.default_rng(1).integers(0,5,size=(6,8)))
    meta={'semantic_type':'atac_insertion_counts','modality':'atac','scale':'raw_counts','unit':'insertion',
          'observation_unit':'cell','axis':'observations_by_features','species':'synthetic','feature_namespace':'assembly:chrom:start-end',
          'feature_version':'v1','normalization':'none','assembly':'test-build','region_set_version':'test-v1',
          'coordinates':'0-based-half-open','chromosome_style':'chr','region_set_sha256':region_digest('test-build',var),
          'source_sha256':'0'*64,'counting_rule':'deduplicated_fragment_ends_in_regions','producer':'synthetic-fixture',
          'producer_version':'1','evidence_kind':'measured'}
    ad.AnnData(x,obs=obs,var=var,uns={'biopack':meta}).write_h5ad(folder/'counts.h5ad')
    req={'protocol_version':'1.0.0','contract_id':'dimensionality_reduction/atac_insertion_embedding@1.0.0',
         'inputs':{'matrix':{'path':'counts.h5ad','sha256':sha256(folder/'counts.h5ad'),'layer':'X','format':'h5ad',**meta}},
         'parameters':{'n_components':2},'execution':{'seed':17,'timeout_seconds':120,'cpus':1,'memory_mb':1024,'network':False}}
    write_json(folder/'valid.json',req)
    import copy
    bad=copy.deepcopy(req);bad['inputs']['matrix']['unit']='fragment'
    write_json(folder/'fragment-unit.invalid.json',bad)
    return req

if __name__=='__main__':make_example(ROOT/'examples/atac-insertions')
