"""Public evaluation-source increment; exclude controller state and model transcripts."""
from pathlib import Path
from datetime import datetime,timezone
import re
import sys
import zipfile
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT))
from biopack.common import read_json,write_json,sha256,require
from biopack.study import verify_files


def main():
    base=ROOT/'artifacts/gpb-prospective-20261129';out=base/'delivery-02';out.mkdir(exist_ok=False)
    acceptance=read_json(base/'terminal-summary-01/acceptance.json');verify_files(acceptance['files'])
    require(acceptance['delivery']['status']=='passed','E_DELIVERY','Portable package incomplete')
    sources=[
        'prospective_interfaces_20261129.py','gpb_pyscn_compare_20261129.py',
        'prepare_gpb_prospective_controller_20261129.py','freeze_gpb_prospective_20261129.py',
        'run_gpb_prospective_20261129.py','prepare_gpb_inherited_replay_20261129.py',
        'run_gpb_inherited_replay_20261129.py','run_gpb_followup_queue_20261129.py',
        'deliver_gpb_prospective_20261129.py','deliver_gpb_prospective_20261129_v2.py',
        'finalize_gpb_portable_20261129.py','diagnose_glmgampoi_numeric_20261129.py',
        'diagnose_glmgampoi_numeric_20261129_v2.py','summarize_gpb_prospective_20261129.py',
        'pyscn_native_environment_20261129.py','pyscn_native_environment_20261129_v2.py',
        'pyscn_native_qualification.py','run_pyscn_native_qualification_20261129.py',
        'tests/test_prospective_interfaces_20261129.py','tests/test_gpb_pyscn_compare_20261129.py',
        'package_gpb_round_20261129.py','package_gpb_round_20261129_v2.py']
    selected={(Path('evaluation')/name).as_posix():ROOT/'evaluation'/name for name in sources}
    for name in ('README.md','docs/gpb-prospective-20261129.md','docs/delivery-status.md','docs/engineering-release.md','docs/manuscript-outline.md'):
        selected[name]=ROOT/name
    for name in ('experiment_onboarding_prospective.py','experiment_supervisor_prospective.py'):
        selected['experimental-controller-overlay/evaluation/'+name]=ROOT/'.development/gpb-prospective-084rc3/evaluation'/name
    # Explicit artifacts only: no jobs database, registry, credentials, connection token,
    # source build contexts, raw model events, hidden query labels or large image/data copies.
    evidence=['harness-tests-01.xml','comparator-tests-01.xml','target-hint-audit-01.json',
        'source-eligibility-02.json','comparison-limitation-01.json','comparison-limitation-02.json','comparison-limitation-03.json',
        'glmgampoi-difference-audit-01.json','terminal-summary-01/acceptance.json','terminal-summary-01/attempts.tsv',
        'batch-01/batch.json','inherited-replay-batch-01/batch.json','portable-delivery-01/report.json',
        'portable-delivery-02/report.json','portable-finalization-01/report.json','archive-restore-01/report.json',
        'glmgampoi-numeric-diagnostic-01/plan.json','glmgampoi-numeric-diagnostic-01/report.json',
        'glmgampoi-numeric-diagnostic-02/plan.json','glmgampoi-numeric-diagnostic-02/report.json','delivery/failure.json']
    for name in evidence:selected['artifacts/gpb-prospective-20261129/'+name]=base/name
    for batch_name in ('batch-01','inherited-replay-batch-01'):
        batch=read_json(base/batch_name/'batch.json')
        for row in batch['attempts']:
            attempt=Path(row['output'])
            paths=[Path(row['external_judge']),attempt/'state.json',attempt/'selected-interface.json',attempt/'model/usage.json']
            for repair in attempt.glob('repair-*'):
                paths.extend(p for name in ('generation.json','build.log','tool.json','repair.patch') if (p:=repair/name).is_file())
            for p in paths:
                if p.is_file():selected[p.relative_to(ROOT).as_posix()]=p
    for round_name in ('glmgampoi-numeric-diagnostic-01','glmgampoi-numeric-diagnostic-02'):
        for p in (base/round_name/'code').iterdir():
            if p.is_file():selected[p.relative_to(ROOT).as_posix()]=p
    for name,p in selected.items():require(p.is_file() and not p.is_symlink(),'E_SOURCE','Missing/unexpected source file: '+name)
    inventory={name:dict(sha256=sha256(p),bytes=p.stat().st_size) for name,p in sorted(selected.items())}
    write_json(out/'source-manifest.json',inventory)
    (out/'README.md').write_text('''# BioPack GPB evaluation increment — 2026-11-29

This is evaluation source and recorded evidence, not a new controller wheel.
The unchanged base source/wheel is the separately verified 0.8.4rc3 release.
Source selection, original comparisons, development replays and diagnostics have
separate denominators. Full superiority is not established. The original formal
4 passed / 5 failed / 3 prerequisite-blocked outcome remains unchanged.

The directly usable offline method bundle is:
D:/BioPack/gpb-prospective-delivery-20261129-02/pyscn/
Use its README.md, run.py, examples/ and checksums.json. It contains real complete
standardized inputs, Docker archive and native SIF. SingularityCE was tested in
a Docker Linux helper; direct HPC/Apptainer are not validated.

The historical experimental scripts retain their original Windows/WSL and data
paths as provenance; this ZIP alone is not a self-contained re-run of all trials.
Model credentials, operator registries, task databases, hidden query labels,
raw model transcripts and large image/data files are deliberately not included.
See docs/gpb-prospective-20261129.md for actual results and remaining work.
''',encoding='utf8')
    archive=out/'biopack-gpb-evaluation-20261129.zip'
    with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
        for name,p in sorted(selected.items()):z.write(p,name)
        z.write(out/'source-manifest.json','increment-source-manifest.json')
        z.write(out/'README.md','INCREMENT-README.md')
    with zipfile.ZipFile(archive) as z:
        require(z.testzip() is None,'E_ARCHIVE','ZIP CRC failure')
        import hashlib
        for name,info in inventory.items():require(hashlib.sha256(z.read(name)).hexdigest()==info['sha256'],'E_CHECKSUM','ZIP differs')
    # Check the new documentation's local evidence links; ignore legitimate web URLs.
    doc=ROOT/'docs/gpb-prospective-20261129.md'
    local=[v for v in re.findall(r'\]\(([^)]+)\)',doc.read_text(encoding='utf8')) if not re.match(r'^[a-z]+://',v)]
    for link in local:require((doc.parent/link.split('#')[0]).exists(),'E_LINK','Missing documentation target: '+link)
    receipt=dict(status='passed',created_utc=datetime.now(timezone.utc).isoformat(),source_files=len(inventory),
        local_document_links_checked=len(local),archive=str(archive),archive_sha256=sha256(archive),bytes=archive.stat().st_size,
        manifest_sha256=sha256(out/'source-manifest.json'),acceptance_sha256=sha256(base/'terminal-summary-01/acceptance.json'),
        portable_bundle=acceptance['delivery']['bundle'],portable_bundle_sha256=acceptance['delivery']['bundle_sha256'],
        controller_changed=False,new_wheel=False,original_formal_result_verified=True,
        prior_archive_failure_sha256=sha256(base/'delivery/failure.json'))
    write_json(out/'verification.json',receipt)
    write_json(out/'checksums.json',{p.name:sha256(p) for p in (archive,out/'source-manifest.json',out/'README.md',out/'verification.json')})
    print(receipt,flush=True)


if __name__=='__main__':main()
