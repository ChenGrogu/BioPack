import json
import threading
from types import SimpleNamespace
import pytest
from biopack.market import runtime_guard as guard
from biopack.market import command_gate, install


@pytest.fixture
def configured(tmp_path, monkeypatch):
    config={'state_dir':str(tmp_path/'controller-health'), 'stop_file':str(tmp_path/'campaign/STOP')}
    monkeypatch.setattr(guard.process,'settings',lambda:{'market_runtime_guard':config})
    monkeypatch.setattr(guard.process,'wsl_distribution',lambda:None)
    return config


def test_default_does_not_probe_operator_runtime(monkeypatch):
    monkeypatch.setattr(guard.process,'settings',lambda:{})
    monkeypatch.setattr(guard.process,'run',lambda *a,**k:pytest.fail('Unexpected runtime command'))
    assert guard.ensure_available() is None


def test_failed_daemon_latches_and_next_call_never_resubmits(configured,monkeypatch):
    calls=[]
    def fail(argv,**kwargs):
        calls.append(argv);return SimpleNamespace(returncode=1,stdout=b'',stderr=b'Cannot connect to Docker daemon')
    monkeypatch.setattr(guard.process,'run',fail)
    with pytest.raises(guard.RuntimeUnavailable):guard.ensure_available()
    with pytest.raises(guard.RuntimeUnavailable):guard.ensure_available()
    assert len(calls)==1
    from pathlib import Path
    assert Path(configured['stop_file']).is_file()
    incidents=list((Path(configured['state_dir'])/'incidents').glob('*.json'))
    assert len(incidents)==1 and 'Cannot connect' in json.loads(incidents[0].read_text())['reason']


def test_stopped_wsl_is_not_started(configured,monkeypatch):
    monkeypatch.setattr(guard.process,'wsl_distribution',lambda:'BioPack-test')
    calls=[]
    def listed(argv,**kwargs):
        calls.append(argv);return SimpleNamespace(returncode=0,stdout='Unrelated\n'.encode('utf-16'),stderr=b'')
    monkeypatch.setattr(guard.process,'run',listed)
    with pytest.raises(guard.RuntimeUnavailable):guard.ensure_available()
    assert calls==[['wsl.exe','--list','--running','--quiet']]


def test_running_wsl_and_healthy_daemon_do_not_clear_existing_incident(configured,monkeypatch):
    monkeypatch.setattr(guard.process,'wsl_distribution',lambda:'BioPack-test')
    def healthy(argv,**kwargs):
        return SimpleNamespace(returncode=0,stdout=('BioPack-test\n'.encode('utf-16-le') if argv[0]=='wsl.exe' else b'"29.1.3"'),stderr=b'')
    monkeypatch.setattr(guard.process,'run',healthy)
    assert guard.ensure_available()['server_version']=='29.1.3'
    guard.latch(configured,'storage disconnect')
    with pytest.raises(guard.RuntimeUnavailable):guard.ensure_available()


@pytest.mark.parametrize('output',[b'null',b'{}',b'""',b'not json'])
def test_invalid_health_response_is_not_success(configured,monkeypatch,output):
    monkeypatch.setattr(guard.process,'run',lambda *a,**k:SimpleNamespace(returncode=0,stdout=output,stderr=b''))
    with pytest.raises(guard.RuntimeUnavailable):guard.ensure_available()


def test_timeout_latches(configured,monkeypatch):
    def timeout(*a,**k):raise guard.process.TimeoutExpired(['docker','info'],30)
    monkeypatch.setattr(guard.process,'run',timeout)
    with pytest.raises(guard.RuntimeUnavailable):guard.ensure_available()


def test_waiter_observes_stop_without_acquiring_or_submitting(tmp_path):
    waiting=threading.Event();stop=threading.Event();done=threading.Event();errors=[]
    def check():
        waiting.set()
        if stop.is_set():raise guard.RuntimeUnavailable('stopped')
    def waiter():
        try:
            with command_gate.file_slot(tmp_path/'slot',check=check):pytest.fail('Waiter acquired occupied slot')
        except guard.RuntimeUnavailable as exc:errors.append(str(exc))
        finally:done.set()
    with command_gate.file_slot(tmp_path/'slot'):
        worker=threading.Thread(target=waiter);worker.start();assert waiting.wait(5)
        stop.set();assert done.wait(5)
    worker.join(5);assert errors==['stopped']


def test_latched_runtime_creates_no_installation_attempt(configured,tmp_path,monkeypatch):
    guard.latch(configured,'disk failed')
    monkeypatch.setattr(guard.process,'run',lambda *a,**k:pytest.fail('Unexpected runtime command'))
    with pytest.raises(guard.RuntimeUnavailable):
        install.install_one(tmp_path/'campaign',{'software_id':'a'*20},'base')
    assert not list((tmp_path/'campaign/installations').glob('*/*/attempt.json'))


def test_stop_does_not_destroy_completed_attempt(configured,tmp_path,monkeypatch):
    from biopack.market.oci import write_json
    root=tmp_path/'campaign';path=root/'installations'/('a'*20)/'001/attempt.json'
    write_json(path,{'status':'installation_checked','source':'frozen-source'})
    before=path.read_bytes();guard.latch(configured,'disk failed')
    monkeypatch.setattr(guard.process,'run',lambda *a,**k:pytest.fail('Unexpected runtime command'))
    assert install.install_one(root,{'software_id':'a'*20},'base')['status']=='installation_checked'
    assert path.read_bytes()==before


def test_guard_path_rejection_does_not_touch_runtime(monkeypatch):
    monkeypatch.setattr(guard.process,'settings',lambda:{'market_runtime_guard':{'state_dir':'relative','stop_file':'relative'}})
    with pytest.raises(ValueError):guard.configuration()


def test_resume_retains_stop_when_runtime_incident_is_open(configured,tmp_path,capsys):
    from biopack.market.cli import main
    from pathlib import Path
    guard.latch(configured,'disk failed')
    stop=Path(configured['stop_file']);before=stop.read_bytes()
    assert main(['--root',str(stop.parent),'resume'])==1
    assert stop.read_bytes()==before
    assert 'incident remains open' in capsys.readouterr().out


def test_no_host_gate_still_checks_configured_health(configured,monkeypatch):
    calls=[]
    monkeypatch.setattr(guard.process,'run',lambda *a,**k:(calls.append(a[0]) or SimpleNamespace(returncode=0,stdout=b'"29.1.3"',stderr=b'')))
    with command_gate.claim(['docker','load'],lambda fields:None):pass
    assert calls==[['docker','info','--format','{{json .ServerVersion}}']]


def test_package_failure_does_not_latch_healthy_runtime(configured,tmp_path,monkeypatch):
    monkeypatch.setattr(guard.process,'Popen',lambda *a,**k:SimpleNamespace(pid=123,wait=lambda:1))
    monkeypatch.setattr(guard.process,'run',lambda *a,**k:SimpleNamespace(returncode=0,stdout=b'"29.1.3"',stderr=b''))
    with pytest.raises(RuntimeError,match='Command failed'):
        install.run_command(['docker','run','method'],tmp_path/'probe.log',{})
    from pathlib import Path
    assert not Path(configured['stop_file']).exists()
    receipt=json.loads((tmp_path/'probe.command.json').read_text())
    assert receipt['exit_code']==1
