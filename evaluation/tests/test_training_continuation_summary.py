"""Reject unfinished continuation evidence; fixtures add no scientific fits."""
import pytest
from biopack.common import write_json, sha256
from evaluation.summarize_training_recovery_20261127 import continuation, seed_checks


def test_waiting_queue_cannot_be_reported_terminal(tmp_path):
    write_json(tmp_path/'report.json',dict(status='waiting_for_complete_multivi'))
    with pytest.raises(Exception,match='still active'):continuation(tmp_path)


def test_changed_continuation_protocol_is_rejected(tmp_path):
    p=tmp_path/'protocol.json';write_json(p,dict(files={}))
    write_json(tmp_path/'report.json',dict(status='blocked_remaining_not_run',protocol_sha256=sha256(p),stages=[]))
    write_json(p,dict(files={},new_budget=9999))
    with pytest.raises(Exception,match='protocol changed'):continuation(tmp_path)


def test_unexecuted_seed_rows_cannot_count_as_successes(tmp_path):
    rows=[dict(dataset=str(i),seed=29,request_sha256='fixture',status='not_run') for i in range(6)]
    p=tmp_path/'lock.json';write_json(p,dict(files={},requests=rows))
    write_json(tmp_path/'report.json',dict(status='incomplete',lock=str(p),lock_sha256=sha256(p),runs=rows,
        completed_adapter_analyses=6,completed_independent_reference_fits=0,passed_comparisons=0))
    with pytest.raises(Exception,match='totals differ'):seed_checks(tmp_path)
