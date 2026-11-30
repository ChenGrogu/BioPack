import pandas as pd
import pytest
from biopack.common import BioPackError
from evaluation.annotation_sif_runs import compare


@pytest.mark.parametrize('mutation',['order','label','null_score','status','duplicate'])
def test_sif_comparison_preserves_meaning_and_identity(tmp_path,mutation):
    frame=pd.DataFrame({'object_id':['a','b'],'label':['T','B'],'assignment_status':['assigned']*2,'score':['']*2,'score_kind':['not_available']*2})
    ref=tmp_path/'original.tsv';actual=tmp_path/'actual.tsv';frame.to_csv(ref,sep='\t',index=False);frame.to_csv(actual,sep='\t',index=False)
    assert compare(actual,ref)['status']=='passed'
    if mutation=='order':frame=frame.iloc[::-1]
    if mutation=='label':frame.loc[0,'label']='B'
    if mutation=='null_score':frame.loc[0,'score']='0'
    if mutation=='status':frame.loc[0,'assignment_status']='unassigned'
    if mutation=='duplicate':frame['object_id']='a'
    frame.to_csv(actual,sep='\t',index=False)
    with pytest.raises(BioPackError):compare(actual,ref)
