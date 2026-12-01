import json
import pandas as pd
import pytest
from evaluation.gpb_pyscn_compare_20261129 import compare


def files(tmp_path):
    actual=tmp_path/'actual';reference=tmp_path/'native';actual.mkdir();reference.mkdir()
    (actual/'result.json').write_text(json.dumps({'outputs':{'core':{'path':'annotations.tsv'}}}))
    native=pd.DataFrame({'object_id':['c1','c2'],'native_label':['beta','rand'],'max_probability':[0.8,0.7]})
    output=pd.DataFrame({'object_id':['c1','c2'],'label':['beta',''],'assignment_status':['assigned','unassigned'],
        'score':[0.8,0.7],'score_kind':['pyscn_class_probability']*2})
    native.to_csv(reference/'reference.tsv',sep='\t',index=False)
    output.to_csv(actual/'annotations.tsv',sep='\t',index=False)
    return actual,reference,output


def test_native_random_class_is_preserved_as_no_reference_label(tmp_path):
    actual,reference,_=files(tmp_path)
    assert compare(actual,reference)['status']=='passed'


@pytest.mark.parametrize('field,value',[
    ('object_id','other'),('label','beta'),('assignment_status','assigned'),
    ('score',0.1),('score_kind','calibrated_probability'),
])
def test_changed_identity_label_status_probability_or_meaning_fails(tmp_path,field,value):
    actual,reference,output=files(tmp_path);output.loc[1,field]=value
    output.to_csv(actual/'annotations.tsv',sep='\t',index=False)
    with pytest.raises(AssertionError):compare(actual,reference)
