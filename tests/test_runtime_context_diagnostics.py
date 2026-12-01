from types import SimpleNamespace
from biopack.packaging import runtime_diagnostics as diagnostics


def setup_context(tmp_path,monkeypatch):
    context=tmp_path/'context with spaces';context.mkdir()
    monkeypatch.setattr(diagnostics.process,'wsl_distribution',lambda:'isolated-test-distro')
    runtime=diagnostics.process.linux_path(str(context.resolve()))
    return context, 'ERROR: failed to build: unable to prepare context: path "'+runtime+'" not found'


def test_existing_context_missing_in_wsl_is_host_failure(tmp_path,monkeypatch):
    context,log=setup_context(tmp_path,monkeypatch);calls=[]
    def probe(args,**kwargs):
        calls.append(args);return SimpleNamespace(returncode=1,stdout='',stderr='stat: No such device')
    monkeypatch.setattr(diagnostics.process,'run',probe)
    result=diagnostics.missing_wsl_context(context,log)
    assert result['scientific_code_repair_appropriate'] is False
    assert result['runtime_path_currently_readable'] is False
    assert calls[0][-2:] == ['--',result['runtime_path']]
    assert 'context with spaces' in calls[0][-1]


def test_other_missing_paths_and_install_failures_do_not_trigger_host_probe(tmp_path,monkeypatch):
    context,log=setup_context(tmp_path,monkeypatch)
    monkeypatch.setattr(diagnostics.process,'run',lambda *a,**k:(_ for _ in ()).throw(AssertionError('Unexpected probe')))
    assert diagnostics.missing_wsl_context(context,'ERROR: No matching distribution found for package') is None
    assert diagnostics.missing_wsl_context(context,log.replace('context with spaces','other context')) is None
    assert diagnostics.missing_wsl_context(context/'missing',log) is None


def test_recovered_path_keeps_build_failure_and_does_not_claim_current_mount_failure(tmp_path,monkeypatch):
    context,log=setup_context(tmp_path,monkeypatch)
    monkeypatch.setattr(diagnostics.process,'run',lambda *a,**k:SimpleNamespace(returncode=0,stdout='directory metadata',stderr=''))
    result=diagnostics.missing_wsl_context(context,log)
    assert result['runtime_path_currently_readable'] is True
    assert result['scientific_code_repair_appropriate'] is False


def test_native_transport_is_not_treated_as_wsl(tmp_path,monkeypatch):
    context,log=setup_context(tmp_path,monkeypatch)
    monkeypatch.setattr(diagnostics.process,'wsl_distribution',lambda:None)
    assert diagnostics.missing_wsl_context(context,log) is None
