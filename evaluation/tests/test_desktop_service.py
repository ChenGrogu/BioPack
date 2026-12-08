import json
import os
from pathlib import Path
import subprocess
import sys
from biopack.desktop_service import configure_paths, publish_connection, service_lock


def test_desktop_paths_do_not_adopt_operator_state(tmp_path, monkeypatch):
    monkeypatch.setenv('BIOPACK_WSL_DISTRO', 'DoNotStartThisDistro')
    monkeypatch.setenv('BIOPACK_ROOT', 'not-this-checkout')
    configure_paths(tmp_path)
    assert Path(os.environ['BIOPACK_ENVIRONMENT_REGISTRY']).parent == tmp_path
    assert Path(os.environ['BIOPACK_KNOWLEDGE_DIR']).parent == tmp_path
    assert 'BIOPACK_WSL_DISTRO' not in os.environ
    assert 'BIOPACK_ROOT' not in os.environ


def test_connection_publish_replaces_atomically_without_stale_temporary(tmp_path):
    publish_connection(tmp_path, {'version': 'old'})
    publish_connection(tmp_path, {'version': 'new'})
    assert json.loads((tmp_path / 'connection.json').read_text()) == {'version': 'new'}
    assert not (tmp_path / 'connection.tmp').exists()


def test_service_lock_refuses_second_start_but_recovers_after_exit(tmp_path):
    script = 'from pathlib import Path;from biopack.desktop_service import service_lock;import sys\nwith service_lock(Path(sys.argv[1])): print("locked")'
    with service_lock(tmp_path):
        second = subprocess.run([sys.executable, '-c', script, str(tmp_path)], capture_output=True, text=True)
        assert second.returncode != 0
    resumed = subprocess.run([sys.executable, '-c', script, str(tmp_path)], capture_output=True, text=True)
    assert resumed.returncode == 0, resumed.stderr
    assert resumed.stdout.strip() == 'locked'
