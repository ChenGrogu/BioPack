import pytest
from biopack.standalone import ensure_mode


@pytest.mark.parametrize('uid,gid,expected',[(1001,1002,'1001:1002'),(0,0,'65532:65532')])
def test_docker_user_preserves_nonroot_ownership(monkeypatch,uid,gid,expected):
    from biopack import standalone
    monkeypatch.setattr(standalone.os,'getuid',lambda:uid,raising=False)
    monkeypatch.setattr(standalone.os,'getgid',lambda:gid,raising=False)
    assert standalone.docker_user()==expected


@pytest.mark.parametrize('present,accepted',[(0o40777,True),(0o40755,False)])
def test_chmod_denial_is_accepted_only_when_permissions_already_present(present,accepted):
    class MountedDirectory:
        def chmod(self,mode):raise PermissionError('mounted Windows volume')
        def stat(self):
            class Result:st_mode=present
            return Result()
    if accepted:ensure_mode(MountedDirectory(),0o777)
    else:
        with pytest.raises(PermissionError):ensure_mode(MountedDirectory(),0o777)
