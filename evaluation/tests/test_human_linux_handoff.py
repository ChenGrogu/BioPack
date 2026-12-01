"""Synthetic transport checks only: never human measurements or method evidence."""
import argparse
from datetime import datetime, timezone, timedelta
import importlib.util
import json
from pathlib import Path
import sys
import types
import pytest
from evaluation import human_baseline_log as log
from evaluation.human_external_judge_relocated import relocated_review
from biopack.common import BioPackError


@pytest.fixture
def helper(tmp_path,monkeypatch):
    # Transport calls are forbidden in these unit tests.
    transport=types.ModuleType('public_transport')
    transport.runtime_command=lambda *args:pytest.fail('No actual runtime in unit check')
    transport.helper_command=transport.runtime_command
    monkeypatch.setitem(sys.modules,'public_transport',transport)
    monkeypatch.setitem(sys.modules,'human_baseline_log',log)
    path=Path(__file__).resolve().parents[1]/'human_linux_workbench.py'
    spec=importlib.util.spec_from_file_location('public_human_workbench_unit',path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    monkeypatch.setattr(module,'PACKET',tmp_path/'packet');module.PACKET.mkdir()
    return module


def fixture(helper,tmp_path,monkeypatch):
    h=helper;lock=tmp_path/'lock.json';h.write(lock,{'fixture':'not a scientific lock'})
    bound=tmp_path/'bound.json';h.write(bound,{'case':'fixture','automatic_lock_sha256':h.sha(lock)})
    h.write(h.PACKET/'packet.json',{'automatic_lock_sha256':h.sha(lock)})
    case=h.PACKET/'cases/fixture';case.mkdir(parents=True)
    h.write(case/'manifest.json',{'budgets':{'max_wall_seconds':21600,'max_repairs':3},'files':{},'contract_id':'fixture'})
    journal=tmp_path/'journal';t=datetime.now(timezone.utc)
    monkeypatch.setattr(log,'now',lambda:(t-timedelta(seconds=1)).isoformat())
    log.initialize(journal,'synthetic-unit-only',bound,'unit fixture','no_code_generation_llm')
    log.event(journal,'source_review')
    work=tmp_path/'work';work.mkdir();h.write(work/'workbench.json',{'case':'fixture','journal':str(journal),'builds':[]})
    return work,journal,bound,lock,t


def test_public_path_escape_rejected(helper,tmp_path):
    with pytest.raises(ValueError,match='outside'):helper.relative(tmp_path,'../secrets')


def test_changed_bound_packet_rejected_before_work(helper,tmp_path,monkeypatch):
    work,journal,bound,_,_=fixture(helper,tmp_path,monkeypatch)
    bound.write_text('{}')
    with pytest.raises(ValueError,match='changed'):helper.gate(work)


def test_stopped_attempt_cannot_continue(helper,tmp_path,monkeypatch):
    work,journal,_,_,t=fixture(helper,tmp_path,monkeypatch)
    monkeypatch.setattr(log,'now',lambda:t.isoformat());log.event(journal,'stopped')
    with pytest.raises(ValueError,match='stopped'):helper.gate(work)


def test_elapsed_wall_budget_includes_waiting(helper,tmp_path,monkeypatch):
    work,journal,_,_,_=fixture(helper,tmp_path,monkeypatch)
    case=helper.PACKET/'cases/fixture/manifest.json';m=helper.read(case);m['budgets']['max_wall_seconds']=0;helper.write(case,m)
    with pytest.raises(ValueError,match='expired'):helper.gate(work)


def test_mutated_public_runtime_rejected_before_build(helper,tmp_path,monkeypatch):
    work,_,_,_,_=fixture(helper,tmp_path,monkeypatch)
    common=helper.PACKET/'common';common.mkdir()
    file=work/'context/runtime/validator.py';file.parent.mkdir(parents=True);file.write_text('original')
    helper.write(common/'manifest.json',{'common_source_files':{'validator.py':{'sha256':helper.sha(file)}}})
    file.write_text('weakened')
    with pytest.raises(ValueError,match='changed'):helper.main(argparse.Namespace(command='build',work=str(work)))


def test_stale_sif_submits_incomplete_instead_of_passing(helper,tmp_path,monkeypatch):
    work,journal,_,_,t=fixture(helper,tmp_path,monkeypatch)
    monkeypatch.setattr(log,'now',lambda:t.isoformat());log.event(journal,'stopped')
    d=work/'delivery';d.mkdir();(d/'image.sif').write_text('fixture not an image')
    (d/'image.docker.tar').write_text('fixture archive')
    helper.write(work/'current-image.json',{'image_id':'new'})
    helper.write(d/'image.json',{'image_id':'old','sif_sha256':helper.sha(d/'image.sif')})
    helper.main(argparse.Namespace(command='submit',work=str(work)))
    assert helper.read(work/'submission/submission.json')['status']=='incomplete'


def test_interrupted_export_without_receipt_submits_incomplete(helper,tmp_path,monkeypatch):
    work,journal,_,_,t=fixture(helper,tmp_path,monkeypatch)
    monkeypatch.setattr(log,'now',lambda:t.isoformat());log.event(journal,'stopped')
    d=work/'delivery';d.mkdir();(d/'image.sif').write_text('partial fixture not an image')
    helper.write(work/'current-image.json',{'image_id':'new'})
    helper.main(argparse.Namespace(command='submit',work=str(work)))
    assert helper.read(work/'submission/submission.json')['status']=='incomplete'


def test_relocated_casepack_preserves_event_chain(helper,tmp_path,monkeypatch):
    _,journal,bound,lock,t=fixture(helper,tmp_path,monkeypatch)
    monkeypatch.setattr(log,'now',lambda:t.isoformat());log.event(journal,'stopped')
    hashes={p.name:helper.sha(p) for p in journal.iterdir()}
    moved=tmp_path/'relocated.json';moved.write_bytes(bound.read_bytes());bound.unlink()
    result=relocated_review(journal,'fixture',21600,lock,moved)
    assert result['activity']['status']=='stopped'
    assert hashes=={p.name:helper.sha(p) for p in journal.iterdir()}
    moved.write_text('{}')
    with pytest.raises(BioPackError) as e:relocated_review(journal,'fixture',21600,lock,moved)
    assert e.value.code=='E_FROZEN'
