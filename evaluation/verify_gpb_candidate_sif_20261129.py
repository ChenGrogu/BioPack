"""A separately frozen full-input SIF replay with the independently installed rc2.

Reuses the actual method image and immutable original-method result. No new
adapter, source-only onboarding, biological cohort, or HPC validation claim.
"""
from datetime import datetime, timezone
import importlib.metadata
import importlib.util
import os
from pathlib import Path
import shutil
import time
from biopack import process
from biopack.common import read_json, write_json, sha256, require
from biopack.execution import run

ROOT = Path('E:/paper2container')


def main():
    require(importlib.metadata.version('biopack-rna-atac') == '0.8.4rc2', 'E_VERSION', 'Use independently installed rc2')
    out = ROOT / 'artifacts/gpb-implementation-20261129/candidate-084rc2/full-sif-replay-01'
    out.mkdir(parents=True, exist_ok=False)
    old_path = ROOT / 'artifacts/formal-recovery-20261126/atac-sif-recovery-03/lock.json'
    old = read_json(old_path)
    method = next(m for m in old['methods'] if m['id'] == 'snapatac2-spectral-binary')
    dataset = old['datasets'][0]
    req_src = Path(dataset['request']); req = read_json(req_src)
    sif = Path(method['sif'])
    require(sha256(sif) == method['files'][str(sif)], 'E_CHECKSUM', 'Historical SIF changed')
    require(sha256(req_src) == dataset['request_sha256'], 'E_CHECKSUM', 'Historical request changed')
    inputs = out / 'input'; inputs.mkdir()
    staged_req = inputs / req_src.name
    shutil.copyfile(req_src, staged_req)
    for d in req['inputs'].values():
        rel = Path(d['path'])
        require(not rel.is_absolute() and '..' not in rel.parts, 'E_PATH', 'Require portable original request')
        source = req_src.parent / rel; target = inputs / rel
        require(sha256(source) == d['sha256'], 'E_CHECKSUM', 'Original input changed')
        target.parent.mkdir(parents=True, exist_ok=True); shutil.copyfile(source, target)
        require(sha256(target) == d['sha256'], 'E_CHECKSUM', 'Full input copy differs')
    previous = read_json(ROOT / 'artifacts/formal-recovery-20261126/atac-sif-recovery-03/report.json')
    ref = next(r for r in previous['runs'] if r['method'] == method['id'])
    reference = Path(ref['reference_copy'])
    require(sha256(reference / 'reference.tsv') == ref['independent_reference']['sha256'], 'E_REFERENCE', 'Native reference changed')
    comparator = ROOT / 'evaluation/atac_compare.py'
    require(sha256(comparator) == 'bc5b1349b110cdffd794eada7d58017ebf47052c21daf05f9f7eebab0554c535',
            'E_FROZEN', 'Original comparison changed')
    import biopack.execution
    manifest = read_json(ROOT / 'artifacts/gpb-implementation-20261129/candidate-084rc2/wheel-check-01/source-manifest.json')
    require(sha256(biopack.execution.__file__) == manifest['files']['biopack/execution.py'], 'E_FROZEN', 'Installed execution differs from built candidate')
    files = [Path(__file__), old_path, staged_req, sif, reference / 'reference.tsv', comparator,
             Path(biopack.execution.__file__), *[inputs / d['path'] for d in req['inputs'].values()]]
    plan = dict(created_utc=datetime.now(timezone.utc).isoformat(), controller='0.8.4rc2',
        contract_id=req['contract_id'], method=method['id'], version=method['tool_record']['version'],
        request_sha256=sha256(staged_req), historical_request_sha256=sha256(req_src),
        input_scope='Complete original 10x capture; no reduction, new seed or parameter change',
        scientific_parameters_changed=False, original_native_result_reused=True,
        adapter_modified=False, image_rebuilt=False, automatic_onboarding=False,
        runtime='singularity', runtime_scope='native_sif_inside_nonroot_docker_helper',
        helper=old['runtimes'][0]['helper_image'], resources=req['execution'],
        original_tolerance=1e-5, comparator_sha256=sha256(comparator),
        files={str(p): sha256(p) for p in files})
    write_json(out / 'plan.json', plan)
    record = dict(status='prepared', plan_sha256=sha256(out / 'plan.json'),
                  scientific_analysis='not_run', independent_fidelity='not_run',
                  new_native_reference_fits=0, direct_hpc='not_run', apptainer='not_run')
    save = lambda: write_json(out / 'report.json', record)
    save(); started = time.monotonic()
    try:
        require(shutil.disk_usage(ROOT).free > 12 * 2**30, 'E_HOST_STORAGE', 'Maintain E storage reserve')
        import psutil
        require(psutil.virtual_memory().available > 5 * 2**30, 'E_MEMORY', 'Native comparator needs available host memory')
        with process.runtime_session():
            require(not process.check_output(['docker', 'ps', '-q'], text=True, timeout=30).strip(), 'E_ACTIVE_JOB', 'Serial scientific replay required')
            os.environ['BIOPACK_JOB_ROOT'] = str(out / 'runtime-jobs')
            os.environ['BIOPACK_CONSOLE_JOB_ID'] = 'gpb-084rc2-full-sif-replay-01'
            record['status'] = 'running'; save()
            result = run(method['id'], staged_req, out / 'analysis', 'singularity',
                         image=str(sif), tool_record=method['tool_record'], runtime_helper=plan['helper'])
        record['scientific_analysis'] = result['status']
        record['result_sha256'] = sha256(out / 'analysis/result.json')
        require(result['status'] == 'passed', 'E_ANALYSIS', 'Actual SIF method failed; see result and logs')
        spec = importlib.util.spec_from_file_location('immutable_original_atac_comparator', comparator)
        module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
        record['comparison'] = module.compare(out / 'analysis', reference)
        record['independent_fidelity'] = record['comparison']['status']
        provenance = read_json(out / 'analysis/provenance.json')
        record['enforced_resources'] = provenance['enforced_resources']
        record['runtime_version'] = provenance['runtime_version']
        for path, checksum in plan['files'].items():
            require(sha256(path) == checksum, 'E_FROZEN', 'Frozen replay input/code changed')
        record['status'] = 'passed_full_input_candidate_sif_replay'
    except Exception as exc:
        record.update(status='failed', code=getattr(exc, 'code', 'E_REPLAY'), error=str(exc))
    record['elapsed_seconds'] = time.monotonic() - started
    record['ended_utc'] = datetime.now(timezone.utc).isoformat(); save()
    print(record['status'], flush=True)


if __name__ == '__main__':
    main()
