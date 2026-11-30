"""Evidence summarization failures; no scientific method is run by these fixtures."""
import pytest
from biopack.common import write_json, sha256
from evaluation.summarize_training_recovery_20261127 import complete_multivi


def bundle(tmp_path, **changes):
    protocol = tmp_path / 'protocol.json'
    write_json(protocol, dict(files={}, planned_runs=2, original_request_deadline_seconds=7200,
                             inner_deadline_seconds=12000))
    report = dict(status='incomplete_diagnostics', runs=[], completed_scientific_fits=0,
                  protocol_sha256=sha256(protocol))
    report.update(changes)
    write_json(tmp_path / 'report.json', report)
    return protocol


def test_running_full_observation_cannot_be_summarized_as_final(tmp_path):
    bundle(tmp_path, status='running')
    with pytest.raises(Exception, match='still running'):
        complete_multivi(tmp_path)


def test_changed_deadline_protocol_is_rejected(tmp_path):
    protocol = bundle(tmp_path)
    write_json(protocol, dict(files={}, planned_runs=2, original_request_deadline_seconds=7200,
                             inner_deadline_seconds=18000))
    with pytest.raises(Exception, match='protocol changed'):
        complete_multivi(tmp_path)


def test_declared_completed_fit_without_completed_row_is_rejected(tmp_path):
    bundle(tmp_path, completed_scientific_fits=1)
    with pytest.raises(Exception, match='Completed-fit count'):
        complete_multivi(tmp_path)
