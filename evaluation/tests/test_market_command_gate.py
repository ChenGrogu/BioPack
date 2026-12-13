import threading
import pytest
from biopack.market import command_gate as gate


def test_host_lock_serializes_and_releases_after_error(tmp_path):
    path=tmp_path/'runtime.lock';waiting=threading.Event();entered=threading.Event()
    def second():
        waiting.set()
        with gate.file_slot(path):entered.set()
    with pytest.raises(RuntimeError):
        with gate.file_slot(path):
            worker=threading.Thread(target=second);worker.start()
            assert waiting.wait(5)
            assert not entered.wait(.4)
            raise RuntimeError('Command failed')
    assert entered.wait(5);worker.join(5);assert not worker.is_alive()


@pytest.mark.parametrize('argv',[['docker','inspect','image'],['docker','run','image'],['docker','logs','job'],['docker','stop','job'],['singularity','exec','method.sif']])
def test_observation_analysis_and_cancel_do_not_take_build_slot(monkeypatch,argv):
    def forbidden():pytest.fail('Non-build command consulted the build gate')
    monkeypatch.setattr(gate.process,'settings',forbidden)
    with gate.claim(argv,lambda fields:pytest.fail('Unexpected admission event')):pass


def test_opt_in_records_queue_endpoints(tmp_path,monkeypatch):
    monkeypatch.setattr(gate.process,'settings',lambda:{'market_command_gate':{'path':str(tmp_path/'slot')}})
    events=[]
    with gate.claim(['docker','load'],events.append):pass
    assert len(events)==2
    assert events[1]['host_slot_acquired']>=events[0]['host_slot_requested']
    assert events[1]['host_queue_seconds']>=0


def test_default_policy_does_not_change_native_commands(monkeypatch):
    monkeypatch.setattr(gate.process,'settings',lambda:{})
    with gate.claim(['docker','build','.'],lambda fields:pytest.fail('Unexpected admission')):pass


def test_relative_gate_path_is_rejected():
    with pytest.raises(ValueError):
        with gate.file_slot('relative.lock'):pass
