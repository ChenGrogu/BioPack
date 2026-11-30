"""Measured region presence input, separate from insertion/fragment counts."""
import numpy as np
from scipy import sparse
from biopack.atac_representation import validate_input as validate_identity
from biopack.common import require


def validate_input(request,base):
    loaded=validate_identity(request,base);a,x=loaded['matrix'];d=request['inputs']['matrix']
    v=x.data if sparse.issparse(x) else np.asarray(x)
    require(np.isin(v,[0,1]).all(),'E_SCALE','Region presence must contain only 0 or 1')
    for key in ('source_counting_unit','binarization'):
        require(a.uns['biopack'].get(key)==d[key],'E_SEMANTICS','Binary provenance differs: '+key)
    return loaded
