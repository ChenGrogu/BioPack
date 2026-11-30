import importlib.metadata
from pathlib import Path
import sys
import anndata as ad
import pandas as pd
from scipy import sparse
from scipy.io import mmread
import snapatac2 as snap

assert importlib.metadata.version('snapatac2') == '2.8.0'
directory=Path(sys.argv[1])
x=sparse.csr_matrix(mmread(directory/'counts.mtx').T)
cells=(directory/'cells.txt').read_text().splitlines()
features=(directory/'regions.txt').read_text().splitlines()
a=ad.AnnData(x,obs=pd.DataFrame(index=cells),var=pd.DataFrame(index=features))
snap.tl.spectral(a,n_comps=int(sys.argv[2]),features=None,random_state=int(sys.argv[3]),
                 sample_size=None,distance_metric='cosine',weighted_by_sd=False)
pd.DataFrame(a.obsm['X_spectral'],index=a.obs_names).to_csv(directory/'embedding.tsv',sep='\t',
                                                           index_label='object_id',float_format='%.17g')
print({name:importlib.metadata.version(name) for name in ('snapatac2','numpy','anndata','scipy')})
