import copy
import pytest
from evaluation.formal_heldout_continue import continuation_rows


def fixture():
    done = dict(case='a', arm='full', status='failed', output='old-trial', external_judge_sha256='receipt')
    new = dict(case='a', arm='generic_agent', status='not_run')
    blocked = dict(case='b', arm='full', status='blocked_prerequisite')
    rows = [done, new, blocked]
    return dict(status='interrupted_incomplete', attempts=rows), dict(execution_order=copy.deepcopy(rows))


def test_continuation_keeps_failed_and_blocked_rows_and_order():
    prior, lock = fixture()
    rows = continuation_rows(prior, lock)
    assert rows == prior['attempts']
    rows[1]['status'] = 'running'
    assert prior['attempts'][1]['status'] == 'not_run'


@pytest.mark.parametrize('mutation', ['reorder', 'started_as_not_run', 'running', 'missing_receipt', 'completed'])
def test_continuation_rejects_reselection_and_ambiguous_retries(mutation):
    prior, lock = fixture()
    if mutation == 'reorder':
        prior['attempts'].reverse()
    elif mutation == 'started_as_not_run':
        prior['attempts'][1]['output'] = 'already-started'
    elif mutation == 'running':
        prior['attempts'][1]['status'] = 'running'
    elif mutation == 'missing_receipt':
        del prior['attempts'][0]['external_judge_sha256']
    else:
        prior['status'] = 'completed_eligible_attempts_and_recorded_blocked_rows'
    with pytest.raises(Exception, match='interrupted|order|launched|indeterminate|evidence'):
        continuation_rows(prior, lock)
