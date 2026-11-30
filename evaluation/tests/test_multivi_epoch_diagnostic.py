import json
from evaluation.multivi_epoch_diagnostic import compare


def files(tmp_path, a, b):
    paths = [tmp_path / name for name in ('a.jsonl', 'b.jsonl')]
    for path, events in zip(paths, (a, b)):
        path.write_text('\n'.join(json.dumps(row) for row in events), encoding='utf8')
    return paths


def test_time_and_python_rng_are_disclosed_separately(tmp_path):
    a = dict(event='step_enter', epoch=0, step=1, rng=dict(torch='same', python='a'), elapsed_seconds=1)
    b = dict(a, rng=dict(torch='same', python='b'), elapsed_seconds=4)
    result = compare(*files(tmp_path, [a], [b]))
    assert result['equal_ignoring_time_and_python_rng']
    assert result['python_rng_differing_events'] == 1


def test_training_divergence_and_tensor_rng_not_ignored(tmp_path):
    a = dict(event='loss', epoch=1, step=84, value=100, rng=dict(torch='a'))
    b = dict(a, value=101, rng=dict(torch='b'))
    result = compare(*files(tmp_path, [a], [b]))
    assert not result['equal_ignoring_time_and_python_rng']
    assert set(result['first_difference']['differing_keys']) == {'value', 'rng'}


def test_missing_events_cannot_pass(tmp_path):
    row = dict(event='step_enter', epoch=0, step=1)
    result = compare(*files(tmp_path, [row, row], [row]))
    assert not result['equal_ignoring_time_and_python_rng']
    assert result['left_events'] == 2 and result['right_events'] == 1
