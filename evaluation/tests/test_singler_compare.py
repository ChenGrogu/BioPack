import importlib.util
from pathlib import Path
import pandas as pd
import pytest
from biopack.common import BioPackError

spec=importlib.util.spec_from_file_location('singler_compare',Path(__file__).parents[1]/'singler_compare.py')
module=importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


@pytest.fixture
def tables(tmp_path):
    actual, reference=tmp_path/'actual',tmp_path/'reference'
    actual.mkdir();reference.mkdir()
    core=pd.DataFrame({'object_id':['c1','c2'],'label':['a','b'],'assignment_status':['assigned']*2,
                       'score':['0.1','0.2'],'score_kind':['singler_delta_next']*2})
    pruned=pd.DataFrame({'object_id':['c1','c2'],'pruned_label':['a',''],'pruned':['FALSE','TRUE']})
    scores=pd.DataFrame({'object_id':['c1','c2'],'a':['0.7','0.1'],'b':['0.6','0.3']})
    for folder in [actual,reference]:
        core.to_csv(folder/('annotations.tsv' if folder==actual else 'original.tsv'),sep='\t',index=False)
        pruned.to_csv(folder/'pruning.tsv',sep='\t',index=False)
        scores.to_csv(folder/'scores.tsv',sep='\t',index=False)
    return actual,reference


def test_valid_identical_outputs(tables):
    assert module.compare(*tables)['status']=='passed'


@pytest.mark.parametrize('target,column,value',[
    ('annotations.tsv','label','b'),('annotations.tsv','object_id','c2'),
    ('annotations.tsv','score',''),('annotations.tsv','score','0.11'),
    ('annotations.tsv','score_kind','probability'),
    ('pruning.tsv','pruned_label',''),('scores.tsv','a','0.71'),
])
def test_rejects_changed_scientific_output(tables,target,column,value):
    path=tables[0]/target
    data=pd.read_csv(path,sep='\t',dtype=str,keep_default_na=False)
    data.loc[0,column]=value
    data.to_csv(path,sep='\t',index=False)
    with pytest.raises(BioPackError,match='differs|identities'):
        module.compare(*tables)
