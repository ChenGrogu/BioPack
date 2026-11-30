"""Mocked precondition units, not real operator measurements or fit evidence."""
from pathlib import Path
import pytest
from biopack.common import write_json,sha256,BioPackError
from evaluation import human_external_judge as judge


@pytest.fixture
def records(tmp_path,monkeypatch):
    lock=tmp_path/'lock.json';write_json(lock,{'unit_test':True})
    packet=tmp_path/'packet.json';write_json(packet,dict(case='scpred',automatic_lock_sha256=sha256(lock)))
    meta=dict(assistance_policy='no_code_generation_llm',casepack_manifest=str(packet),casepack_sha256=sha256(packet),operator_id='unit-test-not-a-person')
    summary=dict(status='stopped',closed_wall_seconds=100)
    monkeypatch.setattr(judge,'events',lambda folder:(meta,[{'unit_test':True},{'unit_test':True}]))
    monkeypatch.setattr(judge,'activity_report',lambda folder:summary)
    return tmp_path,lock,packet,meta,summary


def test_open_journal_cannot_be_completed_control(records):
    root,lock,_,_,summary=records;summary['status']='in_progress'
    with pytest.raises(BioPackError,match='finish the activity journal'):judge.review_journal(root,'scpred',200,lock)


def test_wrong_case_cannot_reuse_another_operator_log(records):
    root,lock,_,_,_=records
    with pytest.raises(BioPackError,match='another case'):judge.review_journal(root,'macs3',200,lock)


def test_over_budget_remains_over_budget(records):
    root,lock,_,_,_=records
    with pytest.raises(BioPackError,match='wall budget exceeded'):judge.review_journal(root,'scpred',50,lock)


def test_assisted_human_not_mixed_with_unassisted(records):
    root,lock,_,meta,_=records;meta['assistance_policy']='human_plus_llm'
    result=judge.review_journal(root,'scpred',200,lock)
    assert result['assistance']=='human_plus_llm'
    assert result['identity_and_assistance_evidence']=='operator_declared_not_independently_proven'


def test_changed_freeze_rejected(records):
    root,lock,_,_,_=records;write_json(lock,{'changed':True})
    with pytest.raises(BioPackError,match='same frozen experiment'):judge.review_journal(root,'scpred',200,lock)
