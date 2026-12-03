import hashlib
from pathlib import Path

import pytest

from biopack.common import BioPackError, sha256
from biopack.packaging import controller


def test_installed_controller_and_build_sources_are_both_frozen(tmp_path, monkeypatch):
    pkg = tmp_path / 'site-packages' / 'biopack'
    root = pkg / '_resources'
    ctx = root / 'biopack'
    ctx.mkdir(parents=True)
    monkeypatch.setattr(controller, '__file__', str(pkg / 'packaging' / 'controller.py'))
    monkeypatch.setattr(controller, 'ROOT', root)
    (pkg / 'main.py').write_text('a')
    with pytest.raises(BioPackError, match='No controller source'):
        controller.agent_hash()
    (ctx / 'main.py').write_text('a')
    a = controller.agent_hash()
    assert a != hashlib.sha256(b'').hexdigest()
    (pkg / 'main.py').write_text('b')
    b = controller.agent_hash()
    assert b != a
    (ctx / 'main.py').write_text('c')
    assert controller.agent_hash() not in (a, b)


def test_checkout_controller_hash_format_unchanged(tmp_path, monkeypatch):
    pkg = tmp_path / 'biopack'
    pkg.mkdir()
    monkeypatch.setattr(controller, '__file__', str(pkg / 'packaging' / 'controller.py'))
    monkeypatch.setattr(controller, 'ROOT', tmp_path)
    path = pkg / 'main.py'
    path.write_text('a')
    assert controller.agent_hash() == hashlib.sha256(('biopack/main.py' + sha256(path)).encode()).hexdigest()
