"""Source archiving guards; these fixture bytes are not scientific results."""
from pathlib import Path
import pytest
from biopack.common import write_json,sha256
from evaluation.archive_frozen_evaluation_sources import archive,verify


def fixture(root):
    src=root/'biopack';src.mkdir();code=src/'code.py';code.write_text('# original fixture')
    secret=root/'.operator/connection.json';secret.parent.mkdir();secret.write_text('{"token":"fixture"}')
    protocol=root/'protocol-lock.json';write_json(protocol,dict(files={str(p):sha256(p) for p in (code,secret)}))
    return code,protocol


def test_snapshot_remains_verifiable_after_workspace_changes(tmp_path):
    code,protocol=fixture(tmp_path);out=tmp_path/'archive'
    report=archive([protocol],out,tmp_path);code.write_text('# later workspace version')
    assert verify(out)['status']=='passed' and report['source_files']==1
    assert not (out/'sources/.operator').exists()


def test_changed_frozen_source_rejected_before_archive_creation(tmp_path):
    code,protocol=fixture(tmp_path);code.write_text('# changed before capture');out=tmp_path/'archive'
    with pytest.raises(Exception,match='differs from frozen'):archive([protocol],out,tmp_path)
    assert not out.exists()


def test_corrupted_snapshot_rejected(tmp_path):
    code,protocol=fixture(tmp_path);out=tmp_path/'archive';archive([protocol],out,tmp_path)
    (out/'sources/biopack/code.py').write_text('# modified archive')
    with pytest.raises(Exception,match='snapshot changed'):verify(out)
