"""Reject promotion of unsuccessful or altered development replay evidence."""
import pytest
from biopack.common import BioPackError, write_json, sha256
from evaluation.failure_recovery_delivery import deliver


def test_failed_replay_does_not_copy_an_image(tmp_path):
    report = tmp_path / 'report.json'
    write_json(report, dict(status='completed_development_replays', heldout=False,
                           attempts=[dict(case='method', status='failed')]))
    with pytest.raises(BioPackError, match='not accepted'):
        deliver('method', tmp_path / 'delivery', report)
    assert not list((tmp_path / 'delivery').glob('*.sif'))
    assert not (tmp_path / 'delivery/bundle.json').exists()


def test_altered_external_judgment_is_not_promoted(tmp_path):
    verdict = tmp_path / 'external.json'
    write_json(verdict, dict(status='passed'))
    prior = sha256(verdict)
    write_json(verdict, dict(status='failed'))
    report = tmp_path / 'report.json'
    write_json(report, dict(status='completed_development_replays', heldout=False,
        attempts=[dict(case='method', status='passed', external_judge=str(verdict), external_judge_sha256=prior)]))
    with pytest.raises(BioPackError, match='Verdict changed'):
        deliver('method', tmp_path / 'delivery', report)
    assert not (tmp_path / 'delivery/bundle.json').exists()


@pytest.mark.parametrize('fidelity,budget', [('failed', True), ('passed', False)])
def test_execution_success_does_not_replace_fidelity_and_budget(tmp_path, fidelity, budget):
    verdict = tmp_path / 'external.json'
    write_json(verdict, dict(status='passed', fidelity=fidelity, budget_compliant=budget))
    report = tmp_path / 'report.json'
    write_json(report, dict(status='completed_development_replays', heldout=False,
        attempts=[dict(case='method', status='passed', external_judge=str(verdict), external_judge_sha256=sha256(verdict))]))
    with pytest.raises(BioPackError, match='acceptance incomplete'):
        deliver('method', tmp_path / 'delivery', report)
    assert not (tmp_path / 'delivery/bundle.json').exists()
