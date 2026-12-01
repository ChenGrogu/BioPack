"""Join actual release checks; keep failed installation and inherited runtime evidence."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib,json,re,tomllib

ROOT=Path(__file__).resolve().parents[1]
BASE=Path('D:/BioPack/gpb-capability-study-20261130')
OUT=ROOT/'artifacts/gpb-capability-execution-20261130/rc16-release-check-01'


def read(path):return json.loads(Path(path).read_text(encoding='utf8'))
def sha(path):
    with Path(path).open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()
def receipt(path):return dict(path=str(path),sha256=sha(path))


def main():
    core=BASE/'engineering-0.8.4rc16'
    assert tomllib.loads((core/'pyproject.toml').read_text())['project']['version']=='0.8.4rc16'
    regression=(OUT/'tests-final.log').read_text(encoding='utf8')
    extra=(OUT/'tests-source-runtime.log').read_text(encoding='utf8')
    assert '937 passed, 2 skipped' in regression and '12 passed' in extra
    assert read(OUT/'regression-run.json')['returncode']==0
    old=(OUT/'old-registry-reproduction.log').read_text(encoding='utf8')
    assert '2 failed, 1 passed' in old
    install_path=ROOT/'artifacts/gpb-capability-execution-20261130/rc16-install-check-02/independent-install.json'
    install=read(install_path);assert install['status']=='passed'
    installed=read(OUT/'installed-registration.json');assert installed['status']=='passed_installed_registration_checks' and installed['registry_preserved']
    assert sha(install['wheel'])==install['wheel_sha256']==installed['wheel_sha256']
    catalog=json.loads((install_path.parent/'installed_catalog.log').read_text(encoding='utf8'));assert catalog['status']=='passed'
    manifest_path=BASE/'candidate-source-03/source-manifest.json';previous=read(manifest_path)['files']
    changes={name:dict(before=expected,after=sha(core/name)) for name,expected in previous.items() if sha(core/name)!=expected}
    assert set(changes)=={'README.md','pyproject.toml','biopack/__init__.py','biopack/registry.py'},set(changes)
    new_test=core/'evaluation/tests/test_registry_rejection.py';assert new_test.is_file()
    inherited=ROOT/'artifacts/gpb-capability-execution-20261130/rc15-runtime-check-02/report.json'
    # This release changes registry commit ordering, not container transport.
    diagnostics=[name for name in previous if name.endswith('/runtime_diagnostics.py')]
    assert len(diagnostics)==1
    for name in ('biopack/process.py','biopack/execution.py',*diagnostics):
        assert sha(core/name)==previous[name]
    report=dict(status='passed_engineering_checks',created_utc=datetime.now(timezone.utc).isoformat(),version='0.8.4rc16',
        regression=dict(passed=949,skipped=2,default_suite_passed=937,explicit_source_runtime_tests_passed=12,
            includes_registry_rejection_tests=True,evidence=[receipt(OUT/'tests-final.log'),receipt(OUT/'tests-source-runtime.log')]),
        catalog=catalog,independent_install=install,independent_install_receipt=receipt(install_path),
        installed_registration=receipt(OUT/'installed-registration.json'),
        runtime_check=dict(**receipt(inherited),scope='Inherited rc15 real Docker path/build/read checks; process/execution/diagnostic modules unchanged; no new runtime analysis claimed'),
        source_changes=changes,new_tests={str(new_test):sha(new_test)},source_parent=receipt(manifest_path),
        retained_failures=dict(old_registry=receipt(OUT/'old-registry-reproduction.log'),first_install=receipt(OUT/'independent-install.json')),
        production_unchanged='0.8.3',scientific_validation='Scientific runs retain frozen controllers; metadata rejection ordering does not change images, interfaces or scientific programs',
        limitation='Checks environment indexing before method-list update; not a general cross-database transaction guarantee',driver_sha256=sha(__file__))
    with (OUT/'acceptance.json').open('x',encoding='utf8') as stream:json.dump(report,stream,indent=2)
    print(report['status'],report['version'],'949 tests plus installed-wheel checks')


if __name__=='__main__':main()
