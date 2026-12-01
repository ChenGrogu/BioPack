import copy
import pytest
from evaluation.collect_gpb_capability_results_20261130 import complete_workflow,group_counts,timing_rows


def test_success_requires_distinct_inputs_in_both_runtime_comparisons():
    r={'status':'passed_complete_workflow','runs':[dict(stage=s,dataset=i,status='passed') for s in ('docker_fidelity','singularity_fidelity') for i in (0,1)]}
    assert complete_workflow(r)
    r['runs'][-1]['dataset']=0
    assert not complete_workflow(r)
    r['runs'][-1]['dataset']=1;r['runs'][-1]['status']='failed'
    assert not complete_workflow(r)
    assert not complete_workflow({'status':'passed_complete_workflow','runs':[{'stage':'build','status':'passed'}]})


def test_failed_and_unrun_families_remain_in_denominator():
    rows=[dict(group='rna',method='a',ability='passed'),dict(group='rna',method='b',ability='failed'),dict(group='atac',method='c',ability='not_run')]
    result=group_counts(rows)
    assert result['rna']=={'selected':2,'complete':1,'completion_fraction':0.5}
    assert result['atac']['selected']==1 and result['atac']['complete']==0
    with pytest.raises(ValueError):group_counts(rows+[copy.deepcopy(rows[0])])


def test_missing_timings_are_not_zeros_and_failed_measurements_retained():
    report={'status':'failed','source_to_delivery_seconds':None,'runs':[{'stage':'docker_analysis','status':'failed','elapsed_seconds':3.5}]}
    rows=timing_rows(report,'report.json','method')
    assert len(rows)==1 and rows[0]['status']=='failed' and rows[0]['seconds']==3.5
    assert rows[0]['row_pointer']=='/runs/0'
