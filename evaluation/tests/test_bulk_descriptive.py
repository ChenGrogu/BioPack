import pandas as pd
import pytest
from evaluation.formal_bulk_descriptive import describe


def example():
    return pd.DataFrame(dict(feature_id=['a','b','c'],effect=[1.,-1.,0.],effect_kind=['log2_fold_change']*3,
        pvalue=[.2,.3,None],padj=[.5,.5,None],test_status=['tested','tested','filtered_or_unestimable']))


def test_empty_significant_union_is_missing_not_perfect_agreement():
    a=example();r,_=describe(a,a.copy(),.05)
    assert r['significant_jaccard'] is None
    assert r['input_features']==3 and r['jointly_tested']==2 and r['excluded_from_pair']==1
    assert r['biological_accuracy'] is None and r['empirical_fdr'] is None


def test_common_tested_universe_does_not_impute_missing_effects():
    a=example();b=a.copy();b.loc[0,'padj']=None
    r,_=describe(a,b,.05)
    assert r['jointly_tested']==1 and r['effect_spearman'] is None


def test_different_feature_identity_or_effect_meaning_rejected():
    a=example();b=a.copy();b.loc[0,'feature_id']='unknown'
    with pytest.raises(Exception,match='universe'):describe(a,b,.05)
    b=a.copy();b['effect_kind']='relative_score'
    with pytest.raises(Exception,match='meanings'):describe(a,b,.05)
