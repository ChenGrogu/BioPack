from evaluation.collect_gpb_capability_results_20261130_v4 import usage_metrics


def test_missing_usage_and_timer_are_not_inferred_as_complete():
    result=usage_metrics({'calls':[{'usage':{'input_tokens':12}},{'usage':None}]})
    assert result['usage_complete'] is False
    assert result['known_input_tokens']==12
    assert result['model_elapsed_seconds'] is None
    assert result['known_cached_input_tokens'] is None


def test_cached_input_is_not_added_twice_and_aliases_are_supported():
    result=usage_metrics({'calls':[{'usage':{'prompt_tokens':100,'completion_tokens':9,'cached_input_tokens':60},'elapsed_seconds':2.5}]})
    assert result['usage_complete'] is True
    assert result['known_input_tokens']==100
    assert result['known_cached_input_tokens']==60
    assert result['known_output_tokens']==9
    assert result['model_elapsed_seconds']==2.5
