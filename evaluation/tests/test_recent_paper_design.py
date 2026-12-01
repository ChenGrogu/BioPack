import pandas as pd
import pytest
from evaluation.gpb_recent_paper_reference import validate_design

PARAMETERS = {'block_column':'cell_line','condition_column':'treatment','reference':'Scramble','target':'R6-Mo'}


def metadata():
    return pd.DataFrame([{'cell_line':b,'treatment':c,'biological_unit':'organoid_culture'} for b in ['S2','S3'] for c in ['Scramble','R6-Mo'] for r in range(4)],index=[f'sample-{i}' for i in range(16)])


def test_repeated_lines_are_preserved_as_blocks():
    _, result=validate_design(metadata(),PARAMETERS)
    assert result['samples']==16 and result['blocks']==2
    assert result['design_rank']==3 and result['residual_df']==13


@pytest.mark.parametrize('problem',['duplicate','confounding','missing','single_line','wrong_unit','same_contrast'])
def test_invalid_design_is_rejected(problem):
    obs=metadata();p=PARAMETERS.copy()
    if problem=='duplicate':obs.index=['one']*len(obs)
    if problem=='confounding':obs.loc[obs.cell_line=='S2','treatment']='Scramble'
    if problem=='missing':obs.loc[obs.index[0],'cell_line']=None
    if problem=='single_line':obs['cell_line']='S2'
    if problem=='wrong_unit':obs['biological_unit']='cell'
    if problem=='same_contrast':p['target']=p['reference']
    with pytest.raises(ValueError):validate_design(obs,p)
