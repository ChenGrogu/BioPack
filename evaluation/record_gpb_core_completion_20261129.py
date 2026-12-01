"""Verify recorded files and write an additive checkpoint, without new acceptance fits."""
from datetime import datetime, timezone
from pathlib import Path
import sys
import xml.etree.ElementTree as ET

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from biopack import process


def main():
    base = ROOT / 'artifacts/gpb-core-completion-20261129'
    target = base / 'acceptance-01.json'
    require(not target.exists(), 'E_OUTPUT_EXISTS', 'Preserve earlier checkpoint')
    previous = read_json(ROOT / 'artifacts/gpb-implementation-20261129/implementation-status-01.json')
    verify_files(previous['evidence'])
    old_lock = read_json(ROOT / 'artifacts/pycistopic-development-20261129/selection-02/lock.json')
    verify_files(old_lock['files'])
    primary = ROOT / 'artifacts/formal-recovery-20261126/heldout-batch-plan-04/batch.json'
    require(sha256(primary) == previous['primary_batch_sha256'], 'E_FROZEN', 'Original comparison changed')
    wheel = read_json(base / 'wheel-check-01/report.json')
    require(wheel['status'] == 'passed_candidate_install_and_full_file_checks', 'E_WHEEL', 'Wheel verification incomplete')
    manifests = [
        (ROOT / '.development/gpb-0.8.4rc2', ROOT / 'artifacts/gpb-implementation-20261129/candidate-084rc2/wheel-check-01/source-manifest.json'),
        (ROOT / '.development/gpb-0.8.4rc3', base / 'wheel-check-01/source-manifest.json')]
    manifest_checks = []
    for source, manifest in manifests:
        data = read_json(manifest)
        verify_files({str(source / name): digest for name, digest in data['files'].items()})
        manifest_checks.append(dict(source=str(source), manifest=str(manifest), sha256=sha256(manifest), files=len(data['files']), status='passed'))
    delivery = read_json(base / 'delivery/checksums.json')
    require(sha256(Path(wheel['wheel'])) == wheel['wheel_sha256'] == delivery['wheel']['sha256'], 'E_CHECKSUM', 'Wheel changed')
    archive = base / 'delivery' / delivery['source_archive']['path']
    require(sha256(archive) == delivery['source_archive']['sha256'], 'E_CHECKSUM', 'Archive changed')
    installed = read_json(base / 'wheel-check-01/installed-check.json')
    require(installed['status'] == 'passed_installed_candidate_checks' and installed['passed'] == installed['total'] == 69,
            'E_ACCEPTANCE', 'Installed file checks did not pass')
    xml = ET.parse(base / 'regression-rc3-01.xml').getroot()
    suites = [xml] if xml.tag == 'testsuite' else list(xml)
    totals = {k: sum(int(s.attrib.get(k, 0)) for s in suites) for k in ('tests', 'failures', 'errors', 'skipped')}
    totals['passed'] = totals['tests'] - totals['failures'] - totals['errors'] - totals['skipped']
    require(totals['passed'] == 784 and totals['skipped'] == 2 and totals['failures'] == totals['errors'] == 0,
            'E_TEST', 'Unexpected regression result')
    contracts = []
    for rel in ('cell_annotation/reference_transfer_v2', 'differential_expression/bulk_design_counts', 'dimensionality_reduction/atac_binary_embedding'):
        path = Path('task_specs') / rel
        spec = read_json(manifests[1][0] / path / 'spec.json')
        for name in ('input.schema.json', 'parameters.schema.json', 'output.schema.json'):
            require(sha256(manifests[0][0] / path / name) == sha256(manifests[1][0] / path / name),
                    'E_FROZEN', 'Input/parameter/output schema changed since rc2')
        contracts.append(dict(contract_id=spec['contract_id'], lifecycle=spec['lifecycle'],
            input_parameter_output_schemas_unchanged=True,
            example_count=sum(x.get('kind') == 'executable_content_example' for x in spec['examples']),
            definition_gaps=spec.get('definition_gaps', []), validation_gaps=spec.get('validation_gaps', [])))
    native_root = base / 'glmgampoi-native-qualification-01'
    native = read_json(native_root / 'report.json')
    plan = read_json(native_root / 'plan.json')
    verify_files(plan['files'])
    require(sha256(native_root / 'plan.json') == native['plan_sha256'], 'E_FROZEN', 'Native plan changed')
    environment = read_json(base / 'glmgampoi-native-environment-03/report.json')
    require(sha256(base / 'glmgampoi-native-environment-03/report.json') == plan['environment_sha256'], 'E_FROZEN', 'Environment receipt changed')
    require(native['status'] == 'passed_native_feasibility' and len(native['runs']) == 2, 'E_NATIVE', 'Native qualification incomplete')
    runs = []
    for row in native['runs']:
        folder = native_root / 'runs' / row['dataset']
        receipt = read_json(folder / 'receipt.json')
        require(sha256(folder / 'receipt.json') == row['receipt_sha256'] and receipt == row['receipt'], 'E_CHECKSUM', 'Receipt changed')
        require(sha256(folder / 'native-result.tsv') == receipt['result_sha256'], 'E_CHECKSUM', 'Native output changed')
        require(row['status'] == 'passed' and row['returncode'] == 0 and row['cleanup']['returncode'] == 0,
                'E_NATIVE', 'Execution/cleanup failed')
        require(row['container_state']['Running'] is False and row['container_state']['OOMKilled'] is False,
                'E_NATIVE', 'Container did not finish normally')
        runs.append(dict(dataset=row['dataset'], status='passed', scope='original_method_native_qualification_only',
            samples=receipt['samples'], features=receipt['features'], request_sha256=row['request_sha256'],
            result_sha256=receipt['result_sha256'], elapsed_seconds=row['elapsed_seconds'],
            independent_adapter_comparison='not_run', automatic_onboarding='not_run'))
    # Inspect the configured runtime only; no restart, image mutation or scientific execution.
    runtime = process.run(['docker', 'ps', '--format', '{{.Names}}'], capture_output=True, text=True, timeout=30)
    runtime_report = dict(status='passed' if runtime.returncode == 0 else 'failed',
        returncode=runtime.returncode, running_containers=runtime.stdout.splitlines(),
        wsl_distribution=process.wsl_distribution(), checked_utc=datetime.now(timezone.utc).isoformat())
    write_json(base / 'runtime-idle-check-01.json', runtime_report)
    retained_failures = []
    for number in ('01', '02'):
        rel = f'glmgampoi-native-environment-{number}/report.json'
        data = read_json(base / rel)
        require(data['status'] == 'failed', 'E_HISTORY', 'Preparation failure changed')
        retained_failures.append(dict(report=rel, status='failed', code=data['code'], elapsed_seconds=data['elapsed_seconds']))
    review = dict(status='qualification_partial', formal_selection_frozen=False, automatic_attempts_started=0,
        previous_review_sha256=sha256(ROOT / 'artifacts/gpb-implementation-20261129/source-screen-01/eligibility-review-01.json'),
        candidate=dict(method='glmGamPoi', version=environment['version'], commit=environment['commit'],
            interface='differential_expression/bulk_design_counts@1.0.0', native_qualification='passed',
            runtime_r='4.5.0', previous_r_assumption='4.4 not measured; corrected before successful build',
            formal_onboarding='not_run', adapter_authored=False, independent_review='pending_real_reviewer'),
        second_task_status='not_selected', exclusions=[dict(method='scClassify', status='incompatible_profile',
            evidence='Prior pinned source review retained; intermediate hierarchy output is not native abstention')],
        exploratory_only=[dict(method=m, status='not_selected_not_executed_not_pinned_eligibility',
            reason=r) for m,r in [
                ('SingleCellNet', 'Public workflow input prerequisites require further verification against the fixed log-RNA interface'),
                ('GSEApy', 'Offline ORA testing universe and zero-overlap behavior require fixed-source verification'),
                ('Scanorama', 'Candidate batch integration profile lacks content validators; no formal compatibility claim')]])
    write_json(base / 'eligibility-review-02.json', review)
    files = [p for p in base.rglob('*') if p.is_file() and p != target and p.suffix not in ('.pyc', '.whl', '.zip')]
    files += [Path(__file__), ROOT / 'docs/gpb-core-completion-20261129.md',
        ROOT / 'evaluation/prepare_gpb_core_catalog_20261129.py', ROOT / 'evaluation/verify_gpb_candidate_084rc3.py',
        ROOT / 'evaluation/archive_gpb_candidate_084rc3.py', ROOT / 'evaluation/run_glmgampoi_native_qualification_20261129.py',
        ROOT / 'evaluation/glmgampoi_native_qualification.py', ROOT / 'evaluation/glmgampoi_native_qualification.R']
    for n in ('', '_v2', '_v3'):
        files.append(ROOT / f'evaluation/glmgampoi_native_environment_20261129{n}.py')
    files += [archive, Path(wheel['wheel'])]
    result = dict(status='recorded_increment_not_project_complete', recorded_utc=datetime.now(timezone.utc).isoformat(),
        candidate_version='0.8.4rc3', production_version='0.8.3', candidate_deployed=False,
        regression=totals, independent_install=dict(status='passed', checks=69, passed=69,
            existing_real_file_checks=39, prior_semantic_diagnostics=12, new_synthetic_validation_examples=18,
            scientific_fits=0, catalogue=installed['catalogue']),
        contracts=contracts, source_manifests=manifest_checks, archive_files=delivery['files'],
        native_method=dict(method='glmGamPoi', version=environment['version'], commit=environment['commit'],
            image_id=environment['image_id'], image_build='passed', source_version_inventory='passed',
            native_qualification=runs, new_native_fits=2, generated_adapter='not_run',
            full_generic_comparison='not_run', standard_method_oci_delivery='not_run', sif_build='not_run',
            apptainer_analysis='not_run', singularity_analysis='not_run', original_method_comparison='not_run',
            developer_preparation=True, retained_failed_preparations=retained_failures),
        previous_sif_evidence='rc2 complete SnapATAC2 SingularityCE Docker-helper execution retained; not repeated for rc3',
        new_formal_model_calls=0, new_automatic_attempts=0, monetary_cost=None,
        original_formal_result=previous['original_formal_result'], primary_batch_sha256=sha256(primary),
        frozen_prior_files_unchanged=len(old_lock['files']), previous_checkpoint_evidence_unchanged=True,
        human_controls='not_run_waiting_real_operators', independent_source_review='not_run',
        direct_linux_hpc='not_run', environment_conflict_build='not_run', environment_reuse_timing=None,
        remaining_work=['second task native qualification and prospective source selection',
            'freeze two methods x Full/Generic and execute with complete real inputs',
            'independent comparisons and offline Docker/SIF method packages',
            'version reuse/conflict build case and independent delivery', 'real human controls'],
        evidence={str(p): sha256(p) for p in files})
    write_json(target, result)
    print(result['status'], 'evidence files', len(result['evidence']), 'previous frozen', len(old_lock['files']))


if __name__ == '__main__':
    main()
