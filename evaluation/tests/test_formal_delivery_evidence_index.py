import copy
import pytest
from evaluation.formal_delivery_evidence_index import ARMS, FAMILIES, launcher_summary, primary_summary


def primary():
    return {'attempts': [dict(case=f, arm=a, status='failed') for f in FAMILIES for a in ARMS]}


def test_retains_failed_and_blocked_denominators():
    doc = primary()
    doc['attempts'][0]['status'] = 'blocked_prerequisite'
    result = primary_summary(doc)
    assert sum(v['planned'] for v in result.values()) == 12
    assert sum(v['outcomes'].get('failed', 0) for v in result.values()) == 11


@pytest.mark.parametrize('change', ['duplicate', 'omit', 'unknown'])
def test_rejects_corrupted_primary_matrix(change):
    doc = primary()
    if change == 'duplicate': doc['attempts'][-1] = copy.deepcopy(doc['attempts'][0])
    elif change == 'omit': doc['attempts'].pop()
    else: doc['attempts'][0]['status'] = 'looks_ok'
    with pytest.raises(Exception, match='primary|Primary|Duplicate'):
        primary_summary(doc)


def test_only_new_launcher_counts_as_new():
    previous = {'runs': [dict(method='a', status='passed', request_sha256='abc')]}
    continuation = {'carried_runs': copy.deepcopy(previous['runs']), 'runs': [dict(method='b', status='passed')]}
    result = launcher_summary(previous, continuation)
    assert result['carried_passes'] == result['new_passes'] == result['new_recorded_rows'] == 1
    continuation['runs'][0]['method'] = 'a'
    with pytest.raises(Exception, match='Repeated'):
        launcher_summary(previous, continuation)


def test_rejects_changed_carried_evidence():
    previous = {'runs': [dict(method='a', status='passed', request_sha256='abc')]}
    continuation = {'carried_runs': [dict(method='a', status='passed', request_sha256='changed')], 'runs': []}
    with pytest.raises(Exception, match='verbatim'):
        launcher_summary(previous, continuation)
