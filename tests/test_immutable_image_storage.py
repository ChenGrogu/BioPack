from pathlib import Path
import os
import stat
import pytest
from biopack.common import BioPackError, sha256
from evaluation.deduplicate_immutable_images import link_identical


def files(tmp_path):
    root = tmp_path / 'project-images'; root.mkdir()
    a = root / 'one'; b = root / 'two'; a.mkdir(); b.mkdir()
    first = a / 'image.sif'; second = b / 'image.sif'
    first.write_bytes(b'fixture archive bytes'); second.write_bytes(first.read_bytes())
    return root, first, second, sha256(first)


def test_atomically_preserves_logical_paths_and_bytes(tmp_path):
    root, first, second, digest = files(tmp_path)
    result = link_identical(root, first, second, digest)
    assert result['status'] == 'passed_shared_immutable_bytes'
    assert os.path.samefile(first, second) and sha256(second) == digest
    assert not second.with_name(second.name + '.biopack-hardlink-tmp').exists()


def test_refuses_different_bytes_without_replacement(tmp_path):
    root, first, second, digest = files(tmp_path)
    second.write_bytes(b'different version')
    with pytest.raises(BioPackError, match='differs'): link_identical(root, first, second, digest)
    assert second.read_bytes() == b'different version' and not os.path.samefile(first, second)


def test_refuses_outside_named_directory(tmp_path):
    root, first, second, digest = files(tmp_path)
    with pytest.raises(BioPackError, match='inside'): link_identical(root / 'one', first, second, digest)
    assert second.exists() and not os.path.samefile(first, second)


def test_failed_atomic_replace_keeps_original(tmp_path, monkeypatch):
    root, first, second, digest = files(tmp_path)
    def denied(*args): raise PermissionError('open file')
    monkeypatch.setattr(os, 'replace', denied)
    with pytest.raises(PermissionError): link_identical(root, first, second, digest)
    assert sha256(second) == digest and not os.path.samefile(first, second)


def test_readonly_canonical_remains_readonly(tmp_path):
    root, first, second, digest = files(tmp_path)
    first.chmod(stat.S_IREAD)
    try:
        result = link_identical(root, first, second, digest)
        assert result['status'] == 'passed_shared_immutable_bytes'
        assert os.path.samefile(first, second)
        assert not (first.stat().st_mode & stat.S_IWRITE)
    finally:
        first.chmod(stat.S_IWRITE)
        second.chmod(stat.S_IWRITE)
