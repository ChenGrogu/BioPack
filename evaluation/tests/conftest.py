"""Keep tests independent of the operator's persistent libraries and runtime."""
import pytest


@pytest.fixture(autouse=True)
def isolated_environment_index(tmp_path, monkeypatch):
    monkeypatch.setenv('BIOPACK_ENVIRONMENT_REGISTRY', str(tmp_path / 'environment-index.sqlite3'))
    monkeypatch.setenv('BIOPACK_KNOWLEDGE_DIR', str(tmp_path / 'knowledge'))
    # tools_registry and the method workspace read this sidecar (including its
    # history), not BIOPACK_TOOL_REGISTRY. Real bundles can have large examples.
    monkeypatch.setenv('BIOPACK_BUNDLE_REGISTRY', str(tmp_path / 'bundles.json'))
    monkeypatch.setenv('BIOPACK_RUNTIME_CONFIG', str(tmp_path / 'unconfigured-runtime.json'))
    monkeypatch.delenv('BIOPACK_WSL_DISTRO', raising=False)
    monkeypatch.delenv('BIOPACK_SINGULARITY_HELPER', raising=False)
    # Unit tests must not start a real Docker activity container on the host.
    monkeypatch.setattr('biopack.process.desktop_docker', lambda: False)
