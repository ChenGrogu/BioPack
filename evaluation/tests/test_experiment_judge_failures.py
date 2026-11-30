"""Failure attribution must not silently turn missing evidence into success."""
from pathlib import Path
from types import SimpleNamespace
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest
import experiment_judge as judge
from biopack.common import write_json, sha256, read_json


def setup_case(tmp_path, *, returncode=0, missing_usage=False):
    requests=[]
    for i in range(2):
        p=tmp_path/f'request-{i}.json'; write_json(p, {'different_real_request_placeholder_for_judge_unit_test': i}); requests.append(str(p))
    lock=tmp_path/'lock.json'
    write_json(lock, dict(files={}, cases=[dict(id='case', requests=requests,
        version_checks=[dict(argv=['Rscript', '-e', 'cat(as.character(packageVersion("pkg")))'], expected='1.2.3')])],
        budgets=dict(max_calls=5, max_total_input_tokens=1000, max_total_output_tokens=1000, max_wall_seconds=100)))
    attempt=tmp_path/'attempt'; attempt.mkdir()
    write_json(attempt/'state.json', dict(lock_sha256=sha256(lock), arm='full', human_interventions=[],
        model_observed=dict(calls=1, input_tokens=10, output_tokens=20, usage_missing_calls=[0] if missing_usage else []),
        elapsed_seconds=30, status='delivered_pending_external_judge', image_id='sha256:unit-test'))
    write_json(tmp_path/'attempt.supervisor.json', dict(status='worker_finished', returncode=returncode))
    return lock, attempt


def test_nonzero_worker_is_not_misreported_as_budget_exhaustion(tmp_path):
    lock, attempt=setup_case(tmp_path, returncode=120)
    result=judge.judge(lock, 'case', attempt, tmp_path/'judge.json')
    assert result['code']=='E_EXPERIMENT_WORKER'
    assert result['budget_compliant'] is None
    assert len(result['runs'])==4 and all(r['status']=='not_run' for r in result['runs'])


def test_missing_token_usage_remains_unknown_and_fails_closed(tmp_path):
    lock, attempt=setup_case(tmp_path, missing_usage=True)
    result=judge.judge(lock, 'case', attempt, tmp_path/'judge.json')
    assert result['code']=='E_MODEL_USAGE_UNKNOWN' and result['budget_compliant'] is None
    assert result['fidelity']=='not_run'


@pytest.mark.parametrize('returncode,version,expected_code', [(2, '', 'E_VERSION_PROBE'), (0, '1.2.4', 'E_VERSION')])
def test_version_query_failure_is_distinct_from_mismatch(tmp_path, monkeypatch, returncode, version, expected_code):
    lock, attempt=setup_case(tmp_path)
    calls=[]
    def probe(command, **kwargs):
        calls.append(command)
        return SimpleNamespace(returncode=returncode, stdout=version, stderr='native diagnostic')
    monkeypatch.setattr(judge.process, 'run', probe)
    result=judge.judge(lock, 'case', attempt, tmp_path/'judge.json')
    assert result['code']==expected_code
    assert '--read-only' in calls[0] and '/tmp:rw,size=64m' in calls[0] and 'HOME=/tmp' in calls[0]
    assert result['software_versions'][0]['stderr']=='native diagnostic'
    assert all(r['status']=='not_run' for r in result['runs'])


def test_timeout_remains_a_budget_failure(tmp_path):
    lock, attempt=setup_case(tmp_path)
    write_json(tmp_path/'attempt.supervisor.json', dict(status='timed_out', returncode=None))
    result=judge.judge(lock, 'case', attempt, tmp_path/'judge.json')
    assert result['code']=='E_EXPERIMENT_BUDGET'
    assert read_json(tmp_path/'judge.json')['status']=='failed'
