"""Trusted task-specific readers, separate from arena execution."""
import numpy as np
import pandas as pd
from biopack.common import require, resolve, sha256


def differential_summary(request, data, result, output, parameters):
    """Descriptive only: no truth labels and no accuracy/ranking claims."""
    require(set(parameters)=={'alpha'} and 0 < parameters['alpha'] < 1,'E_METRIC','Specify alpha in (0,1)')
    require(parameters['alpha']==request['parameters']['alpha'],'E_METRIC','Metric/request alpha mismatch')
    core=result['outputs']['core']; path=resolve(output,core['path'])
    require(core['semantic_type']=='differential_features' and sha256(path)==core['sha256'],'E_METRIC','Wrong result type/checksum')
    table=pd.read_csv(path,sep='\t',dtype={'feature_id':str})
    expected=list(data['matrix'][0].var_names)
    require(list(table.feature_id)==expected,'E_METRIC','Feature IDs/order/coverage differ from request')
    require((table.effect_kind=='log2_fold_change').all(),'E_METRIC','Effect meaning is not log2 fold change')
    require(table.test_status.isin(['tested','filtered_or_unestimable']).all(),'E_METRIC','Unknown test status')
    tested=table.test_status.eq('tested')
    require(table.loc[tested,['effect','statistic','pvalue','padj']].notna().all().all(),'E_METRIC','Tested row missing statistics')
    for col in ('effect','statistic','pvalue','padj'):
        v=table[col].dropna().to_numpy(); require(np.isfinite(v).all(),'E_METRIC','Nonfinite statistics')
        if col in ('pvalue','padj'): require(((v>=0)&(v<=1)).all(),'E_METRIC','Probability outside [0,1]')
    significant=tested & table.padj.lt(parameters['alpha'])
    return {'semantic_type':'descriptive_differential_summary','feature_count':len(table),
            'tested':int(tested.sum()),'filtered_or_unestimable':int((~tested).sum()),
            'significant':int(significant.sum()),'positive_significant':int((significant & table.effect.gt(0)).sum()),
            'negative_significant':int((significant & table.effect.lt(0)).sum()),
            'alpha':parameters['alpha'],'direction':request['parameters']['contrast'],
            'accuracy':None,'reason':'No differential ground truth; discovery count is not method quality'}
