import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import pytest
import human_baseline_log as journal


def initialized(tmp_path,monkeypatch):
    stamps=iter(['2026-11-25T00:00:00+00:00','2026-11-25T00:01:00+00:00','2026-11-25T00:06:00+00:00','2026-11-25T00:11:00+00:00'])
    # Guard timestamps are not measured events.
    from contextlib import nullcontext
    monkeypatch.setattr(journal,'exclusive',lambda path:nullcontext())
    monkeypatch.setattr(journal,'now',lambda:next(stamps))
    case=tmp_path/'case.json';case.write_text('{}');out=tmp_path/'human'
    journal.initialize(out,'unit-test-operator',case,'test only','no_code_generation_llm')
    return out


def test_measured_wait_and_active_time_are_separate(tmp_path,monkeypatch):
    out=initialized(tmp_path,monkeypatch)
    journal.event(out,'adapter');journal.event(out,'waiting');journal.event(out,'stopped')
    r=journal.report(out)
    assert r['active_seconds']==300 and r['closed_interval_seconds']['waiting']==300
    assert r['closed_wall_seconds']==600 and r['unrecorded_pre_start_time'] is None
    with pytest.raises(ValueError,match='immutable'):journal.event(out,'adapter')


def test_forgotten_interval_is_not_reassigned_to_active_work(tmp_path,monkeypatch):
    out=initialized(tmp_path,monkeypatch)
    journal.event(out,'adapter');journal.event(out,'waiting',uncollected=True);journal.event(out,'stopped')
    r=journal.report(out)
    assert r['active_seconds']==0 and r['closed_interval_seconds']['uncollected']==300


def test_changed_activity_is_detected(tmp_path,monkeypatch):
    out=initialized(tmp_path,monkeypatch);journal.event(out,'adapter')
    p=out/'events.jsonl';p.write_text(p.read_text().replace('adapter','waiting'))
    with pytest.raises(ValueError,match='integrity'):journal.report(out)


def test_new_operator_parent_created_without_overwriting_an_attempt(tmp_path):
    case=tmp_path/'case.json';case.write_text('{}')
    destination=tmp_path/'new-study'/'new-operator'/'attempt01'
    journal.initialize(destination,'unit-test-operator',case,'test only','no_code_generation_llm')
    initial=(destination/'operator.json').read_bytes()
    with pytest.raises(FileExistsError):
        journal.initialize(destination,'another-operator',case,'test only','no_code_generation_llm')
    assert (destination/'operator.json').read_bytes()==initial
