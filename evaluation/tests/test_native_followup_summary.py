import json
import pytest
from evaluation.summarize_native_followup_20261128 import stage_summary,stage_timings


def test_running_native_is_not_a_terminal_result():
    with pytest.raises(Exception,match='still running'):stage_summary(dict(id='multivi_unobserved',status='running'))


def test_numerical_failure_does_not_become_packaging_success():
    row=dict(id='multivi_unobserved',status='completed_unobserved_native_repeat',completed_native_fit=True,
        returncode=0,epochs_by_metric={},native_comparisons={'historical_unobserved':{'status':'failed'}})
    result=stage_summary(row)
    assert result['completed_native_fit'] and not result['packaging_acceptance']
    assert result['native_comparisons']['historical_unobserved']['status']=='failed'
    assert result['epochs_by_metric'] is None


def test_nonzero_exit_cannot_count_as_a_completed_fit():
    with pytest.raises(Exception,match='successful container exit'):
        stage_summary(dict(id='pycistopic_second',status='completed_second_input_native_fit',completed_native_fit=True,returncode=124))


def test_trace_prefix_is_not_extrapolated_to_full_fit(tmp_path):
    events=[dict(event='call',function='_sample_topics',invocation=0,elapsed_seconds=2),
        dict(event='return',function='_sample_topics',invocation=0,elapsed_seconds=7),
        dict(event='call',function='_sample_topics',invocation=1,elapsed_seconds=8)]
    (tmp_path/'worker-1.jsonl').write_text('\n'.join(map(json.dumps,events))+'\n{"unfinished":')
    result=stage_timings(tmp_path)
    assert result['completed_sampling_iterations']==1 and not result['worker_finished']
    assert result['sampling_seconds_total']==5 and result['final_cgroup'] is None
