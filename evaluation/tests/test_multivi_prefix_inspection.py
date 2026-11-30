"""Synthetic observer fixtures are not method analysis evidence."""
import json
from evaluation.inspect_multivi_trace_prefix import inspect


def files(tmp_path, rows):
    paths=[tmp_path/'left.jsonl', tmp_path/'right.jsonl']
    for path, values in zip(paths, rows):
        path.write_text(''.join(json.dumps(v)+'\n' for v in values))
    return paths


def event(loss=1, **kwargs):
    return dict(event='loss', epoch=0, step=1, value=loss, **kwargs)


def test_prefix_does_not_count_missing_tail_as_agreement(tmp_path):
    left,right=files(tmp_path,[[event(),event(2)],[event()]])
    result=inspect(left,right)
    assert result['compared_events']==1 and result['differing_events']==0
    assert not result['complete_trace_comparison'] and not result['analysis_acceptance']


def test_incomplete_json_is_not_counted_or_modified(tmp_path):
    left,right=files(tmp_path,[[event(),event(2)],[event()]])
    with right.open('ab') as stream:stream.write(b'{"event":')
    before=right.read_bytes(); result=inspect(left,right)
    assert result['compared_events']==1
    assert right.read_bytes()==before
    assert result['compared_prefixes'][1]['compared_bytes'] < len(before)


def test_real_difference_is_preserved_despite_ignored_observation_fields(tmp_path):
    left,right=files(tmp_path,[[event(elapsed_seconds=1,rng={'python':'a'})],
                             [event(2,elapsed_seconds=9,rng={'python':'b'})]])
    result=inspect(left,right)
    assert result['differing_events']==1 and result['top_level_python_rng_differing_events']==1
    assert result['first_difference']['differing_keys']==['value']
