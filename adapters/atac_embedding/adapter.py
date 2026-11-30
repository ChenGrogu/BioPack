"""Two native ATAC workflows behind the same insertion-count interface."""
from pathlib import Path
import subprocess
import tempfile

import anndata as ad
import numpy as np
import pandas as pd
from scipy import sparse
from scipy.io import mmread, mmwrite

from biopack.common import require, sha256


def _run(request, loaded, output, method, command, transformations):
    a, x = loaded['matrix']
    with tempfile.TemporaryDirectory(prefix='atac-', dir='/work') as temp:
        work = Path(temp)
        physical = sparse.csc_matrix(x.T)
        mmwrite(work/'counts.mtx', physical, field='integer', symmetry='general')
        back = sparse.csc_matrix(mmread(work/'counts.mtx'))
        require(back.shape == physical.shape and (back != physical).nnz == 0,
                'E_CONVERSION', 'Sparse count roundtrip changed values')
        pd.Series(a.obs_names).to_csv(work/'cells.txt', index=False, header=False)
        pd.Series(a.var_names).to_csv(work/'regions.txt', index=False, header=False)
        args = command + [str(work), str(request['parameters']['n_components']), str(request['execution']['seed'])]
        with (output/'logs'/f'{method}.log').open('w') as log:
            subprocess.run(args, check=True, stdout=log, stderr=subprocess.STDOUT)
        frame = pd.read_csv(work/'embedding.tsv', sep='\t', index_col=0)
        require(list(frame.index.astype(str)) == list(a.obs_names), 'E_ID', 'Original method changed cell order')
        result = ad.AnnData(frame.to_numpy(dtype=float), obs=a.obs.copy(),
                            var=pd.DataFrame(index=[f'dimension_{i+1}' for i in range(frame.shape[1])]))
        d = request['inputs']['matrix']
        result.uns['biopack'] = {'semantic_type':'embedding', 'scale':'embedding', 'modality':'atac',
                                 'unit':'latent_coordinate', 'method':method,
                                 'source_contract_id':request['contract_id'], 'source_matrix_sha256':d['sha256'],
                                 'source_region_set_sha256':d['region_set_sha256']}
        result.write_h5ad(output/'embedding.h5ad')
    transformations = [{'operation':'sparse_matrix_market_transpose','from':'cells_by_regions','to':'regions_by_cells',
                        'count_values_roundtrip':'exact','feature_selection':'none'}, *transformations]
    return {'path':'embedding.h5ad','format':'h5ad','semantic_type':'embedding','sha256':sha256(output/'embedding.h5ad')}, transformations


def signac(request, loaded, output):
    return _run(request, loaded, output, 'Signac-1.14.0-LSI',
                ['Rscript','--vanilla','/opt/biopack/helpers/signac.R'],
                [{'operation':'Signac::RunTFIDF','method':1,'scale.factor':10000},
                 {'operation':'Signac::RunSVD','scale.embeddings':True,'tol':1e-5,'components':'all, including first'}])


def snap(request, loaded, output):
    return _run(request, loaded, output, 'SnapATAC2-2.8.0-spectral',
                ['/opt/snap-env/bin/python','-I','/opt/biopack/helpers/snap.py'],
                [{'operation':'snapatac2.tl.spectral','distance_metric':'cosine','features':None,
                  'weighted_by_sd':False,'feature_weights':'native IDF default','sample_size':None}])
