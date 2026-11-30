"""R package compilation metadata is source, not an optional binary asset."""
import io
import json
from pathlib import Path
import tarfile
import pytest
from biopack.packaging import sources
from biopack.common import BioPackError


@pytest.mark.parametrize('name',['src/Makevars','src/Makevars.win','configure','configure.ac','cleanup','renv.lock'])
def test_local_snapshot_retains_native_build_metadata(tmp_path,name):
    source=tmp_path/'src';p=source/name;p.parent.mkdir(parents=True);p.write_text('PKG_LIBS=$(LAPACK_LIBS) $(BLAS_LIBS)\n')
    dest=tmp_path/'out';files=sources.snapshot_tree(source,dest)
    assert [f['path'] for f in files]==[name] and (dest/name).read_bytes()==p.read_bytes()


def test_archive_and_snapshot_keep_makevars_but_exclude_credentials(tmp_path,monkeypatch):
    commit='a'*40
    def fetch(url,path,limit):
        if str(path).endswith('commit.json'):Path(path).write_text(json.dumps({'sha':commit}));return
        with tarfile.open(path,'w:gz') as t:
            for name,body in [('src/Makevars','PKG_LIBS=$(BLAS_LIBS)'),('configure','#!/bin/sh\nexit 0\n'),('.aws/config','private'),('model-settings.json','private')]:
                b=body.encode();m=tarfile.TarInfo('repo-'+commit+'/'+name);m.size=len(b);t.addfile(m,io.BytesIO(b))
    monkeypatch.setattr(sources,'download',fetch)
    checkout=tmp_path/'checkout';assert sources.archive_checkout('https://github.com/example/pkg','main',checkout)==commit
    files=sources.snapshot_tree(checkout,tmp_path/'snapshot')
    assert {x['path'] for x in files}=={'src/Makevars','configure'}
    assert not (checkout/'.aws/config').exists()


def test_native_metadata_does_not_allow_archive_path_escape(tmp_path,monkeypatch):
    def fetch(url,path,limit):
        if str(path).endswith('commit.json'):Path(path).write_text(json.dumps({'sha':'a'*40}));return
        with tarfile.open(path,'w:gz') as t:
            m=tarfile.TarInfo('repo/../../Makevars');m.size=1;t.addfile(m,io.BytesIO(b'x'))
    monkeypatch.setattr(sources,'download',fetch)
    with pytest.raises(BioPackError,match='Unsafe archive'):sources.archive_checkout('https://github.com/example/pkg','main',tmp_path/'checkout')
