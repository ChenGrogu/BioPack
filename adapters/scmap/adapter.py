"""scmap 1.28.0 cluster projection workflow; executed in a container only."""
from pathlib import Path
import subprocess
import tempfile

import numpy as np
import pandas as pd
from scipy import sparse
from scipy.io import mmread, mmwrite

from biopack.common import require, sha256


def run(request, loaded, output):
    work = Path('/work')
    require(work.is_dir(), 'E_RUNTIME', 'scmap adapter requires the container work directory')
    query, query_matrix = loaded['query']
    reference, reference_matrix = loaded['reference']
    require(query.var_names.equals(reference.var_names), 'E_IDENTITY', 'Feature order differs')
    with tempfile.TemporaryDirectory(prefix='scmap-', dir=work) as temporary:
        directory = Path(temporary)
        conversion = []
        for name, obj, values in [('query', query, query_matrix), ('reference', reference, reference_matrix)]:
            matrix = sparse.csc_matrix(values.T, dtype=np.float64)
            matrix.sum_duplicates()
            matrix.eliminate_zeros()
            path = directory / (name + '.mtx')
            mmwrite(path, matrix, field='real', precision=17, symmetry='general')
            restored = sparse.csc_matrix(mmread(path))
            require(restored.shape == matrix.shape and (restored != matrix).nnz == 0,
                    'E_CONVERSION', 'Matrix Market conversion changed values')
            ids = pd.DataFrame({'object_id': obj.obs_names})
            if name == 'reference':
                ids['label'] = obj.obs['label'].astype(str).to_numpy()
            ids.to_csv(directory / (name + '.tsv'), sep='\t', index=False)
            conversion.append({'role': name, 'from': request['inputs'][name]['layer'],
                               'to': 'genes_by_cells_sparse_matrix_market', 'nnz': matrix.nnz,
                               'value_roundtrip': 'exact', 'normalization_applied': False,
                               'feature_selection': 'scmap dropout-based selection of 500 reference features, threshold 0.7'})
        pd.DataFrame({'feature_id': query.var_names}).to_csv(directory / 'features.tsv', sep='\t', index=False)
        command = ['Rscript', '--vanilla', '/opt/biopack/helpers/run_scmap.R',
                   str(directory), str(output), str(request['execution']['seed'])]
        with (output / 'logs' / 'scmap.log').open('w', encoding='utf-8') as log:
            subprocess.run(command, check=True, stdout=log, stderr=subprocess.STDOUT)
    core = output / 'annotations.tsv'
    return {'path': core.name, 'format': 'tsv', 'semantic_type': 'annotations', 'sha256': sha256(core)}, conversion
