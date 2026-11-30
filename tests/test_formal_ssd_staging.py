"""Transport checks only; these fixtures are never biological evidence."""
import hashlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from biopack.common import BioPackError
from evaluation import formal_macs3_ssd_references as staging


def source(tmp_path):
    p = tmp_path / 'complete.bin'
    p.write_bytes(b'distinct complete source bytes\x00\xff')
    return p, hashlib.sha256(p.read_bytes()).hexdigest()


def test_copy_hash_and_independent_readback(tmp_path, monkeypatch):
    p, digest = source(tmp_path)
    target = tmp_path / 'active.bin'
    monkeypatch.setattr(staging.shutil, 'disk_usage', lambda _: SimpleNamespace(free=4 * 1024**3))
    result = staging.stage(p, target, digest)
    assert result['sha256'] == digest and target.read_bytes() == p.read_bytes()
    assert result['bytes'] == p.stat().st_size


def test_preserve_existing_destination(tmp_path):
    p, digest = source(tmp_path)
    target = tmp_path / 'active.bin'
    target.write_bytes(b'prior job result')
    with pytest.raises(BioPackError, match='New explicit input staging required'):
        staging.stage(p, target, digest)
    assert target.read_bytes() == b'prior job result'


def test_refuse_wrong_digest_and_retain_failed_copy(tmp_path, monkeypatch):
    p, _ = source(tmp_path)
    target = tmp_path / 'active.bin'
    monkeypatch.setattr(staging.shutil, 'disk_usage', lambda _: SimpleNamespace(free=4 * 1024**3))
    with pytest.raises(BioPackError, match='Complete source/SSD readback differs'):
        staging.stage(p, target, '0' * 64)
    assert target.exists() and p.exists()


def test_reserve_space_before_starting_copy(tmp_path, monkeypatch):
    p, digest = source(tmp_path)
    target = tmp_path / 'active.bin'
    monkeypatch.setattr(staging.shutil, 'disk_usage', lambda _: SimpleNamespace(free=p.stat().st_size + 1024**3))
    with pytest.raises(BioPackError, match='headroom'):
        staging.stage(p, target, digest)
    assert not target.exists()


def test_detect_readback_corruption(tmp_path, monkeypatch):
    p, digest = source(tmp_path)
    target = tmp_path / 'active.bin'
    monkeypatch.setattr(staging.shutil, 'disk_usage', lambda _: SimpleNamespace(free=4 * 1024**3))
    monkeypatch.setattr(staging, 'sha256', lambda _: '0' * 64)
    with pytest.raises(BioPackError, match='readback differs'):
        staging.stage(p, target, digest)
