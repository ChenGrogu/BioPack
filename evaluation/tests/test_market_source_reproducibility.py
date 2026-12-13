import io,tarfile
from biopack.market.script_recipe import code_archive


def test_repacking_same_source_does_not_change_code_identity(tmp_path):
    source=tmp_path/'upstream.tar.gz'
    with tarfile.open(source,'w:gz') as tar:
        data=b'def original_method():\n    return 1\n'
        item=tarfile.TarInfo('repo/main.py');item.size=len(data);item.mtime=123
        tar.addfile(item,io.BytesIO(data))
    first=code_archive(source,['main.py'],tmp_path/'first.tar.gz')
    second=code_archive(source,['main.py'],tmp_path/'second.tar.gz')
    assert first['code_archive_sha256']==second['code_archive_sha256']
    assert first['files']==second['files']
    with tarfile.open(tmp_path/'first.tar.gz') as tar:
        assert tar.extractfile('main.py').read()==data
