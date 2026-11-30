import json
from types import SimpleNamespace
from contextlib import nullcontext
from evaluation import native_progress


def test_terminal_failure_cannot_be_overruled_by_old_trace(tmp_path,monkeypatch):
    report=tmp_path/'report.json';report.write_text(json.dumps(dict(status='failed',code='E_RUNTIME_HOST')))
    (tmp_path/'output').mkdir();(tmp_path/'output/worker-1.jsonl').write_text('{"event":"call","function":"_initialize"}\n')
    def forbidden(*a,**k):raise AssertionError('A terminal report must be read first')
    monkeypatch.setattr(native_progress.process,'run',forbidden)
    row=native_progress.sample(report)
    assert row['active'] is False and row['report_status']=='failed' and row['code']=='E_RUNTIME_HOST'


def test_running_report_with_exited_container_is_not_active(tmp_path,monkeypatch):
    image='sha256:'+'c'*64
    report=tmp_path/'report.json';report.write_text(json.dumps(dict(status='running',container_name='owned',
        owner_label='token',command=['docker','run','--entrypoint','python',image])))
    monkeypatch.setattr(native_progress.process,'runtime_session',nullcontext)
    monkeypatch.setattr(native_progress.process,'run',lambda *a,**k:SimpleNamespace(returncode=0,
        stdout=json.dumps([dict(Image=image,Config=dict(Labels={'biopack.reference.owner':'token'}),State=dict(Running=False,ExitCode=255))])))
    row=native_progress.sample(report)
    assert row['active'] is False and row['status']=='container_stopped_report_not_finalized'
