"""Replay the first immutable limma image after host recovery, outside scoring.

No model calls, rebuild, adapter edits, tolerance changes or replacement of the
failed formal trial. This is a separately labelled technical recovery.
"""
from datetime import datetime, timezone
from pathlib import Path
import os
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.execution import run
from biopack.packaging.controller import convert_sif
from biopack.study import verify_files
from biopack.validation import validate_inputs, validate_output
from evaluation.experiment_judge import native_bulk
from evaluation.experiment_storage import run_with_receipt
from evaluation.formal_serial_recovery_v3 import idle

SSD = ROOT / 'artifacts/formal-recovery-20261126'
STUDY = Path('D:/BioPack/formal-study-20261125')


def main():
    out = SSD / 'limma-host-replay-01'
    out.mkdir(exist_ok=False)
    lock_path = STUDY / 'heldout-selection-01/lock.json'
    lock = read_json(lock_path)
    trial = STUDY / 'heldout-comparison-01/limma_voom__full'
    state = read_json(trial / 'state.json')
    require(state['status'] == 'failed', 'E_STATE', 'Original trial must be terminal')
    image = state['attempts'][0]['image_id']
    source_tool = trial / 'repair-00/tool.json'
    (out / 'tool.json').write_bytes(source_tool.read_bytes())
    tool = read_json(out / 'tool.json')
    require(tool['image'] == image, 'E_IMAGE', 'Original first image/tool mismatch')
    case = next(c for c in lock['cases'] if c['id'] == 'limma_voom')
    files = {str(p): sha256(p) for p in [
        lock_path, trial / 'state.json', source_tool, out / 'tool.json',
        ROOT / 'evaluation/experiment_judge.py',
        ROOT / 'evaluation/experiment_storage.py',
    ]}
    protocol = dict(
        driver_sha256=sha256(__file__), files=files, image_id=image,
        selection='First built image, selected before observing any successful scientific replay',
        prior_formal_status='failed', formal_score_changed=False,
        model_calls=0, adapter_modifications=False, builds=0,
        requests=case['requests'], comparator=case['comparator'],
        planned_runs=4, human_intervention='Explicit post-failure host recovery and replay',
        claim='Technical delivery only; never counted as a successful original automatic trial',
    )
    write_json(out / 'protocol.json', protocol)
    report = dict(status='waiting_for_existing_recovery_queues',
                  started_utc=datetime.now(timezone.utc).isoformat(),
                  protocol_sha256=sha256(out / 'protocol.json'), runs=[],
                  automatic_success=False, prior_formal_trial_unchanged=True)

    def save():
        write_json(out / 'report.json', report)

    save()
    started = time.monotonic()
    try:
        gate = SSD / 'bulk-atac-complete-recovery-02/report.json'
        while not gate.is_file() or read_json(gate).get('status') not in ('passed', 'incomplete', 'blocked'):
            require(time.monotonic() - started < 5 * 86400, 'E_UPSTREAM_TIMEOUT', 'Bounded five-day wait expired')
            time.sleep(10)
        report.update(status='running', gate_sha256=sha256(gate))
        save()
        verify_files(files)
        verify_files(lock['files'])
        jobroot = ROOT / '.runtime/limma-host-replay-01'
        os.environ['BIOPACK_JOB_ROOT'] = str(jobroot)
        images = STUDY / 'limma-host-replay-images-01'
        with process.runtime_session():
            idle()
            actual = process.check_output(['docker', 'image', 'inspect', image, '--format', '{{.Id}}'], text=True, timeout=30).strip()
            require(actual == image, 'E_IMAGE', 'Original image unavailable or mismatched')
            report['artifacts'] = convert_sif(image, images, dict(
                sif_builder_image=lock['sif_builder_image'], build_timeout_seconds=1800, sif_tmpfs_mb=4096))
            save()
            require(report['artifacts']['sif']['status'] == 'passed', 'E_SIF', 'SIF conversion failed')
            for backend in ('docker', 'singularity'):
                for index, request in enumerate(case['requests']):
                    idle()
                    verify_files(files)
                    dest = out / backend / str(index + 1)
                    row = dict(runtime=backend, request=request, request_sha256=sha256(request),
                               output=str(dest), status='running', comparison='not_run')
                    report['runs'].append(row)
                    save()
                    tick = time.monotonic()
                    try:
                        result = run_with_receipt(run, jobroot, tool['tool_id'], request, dest, backend,
                            image=image if backend == 'docker' else str(images / 'image.sif'),
                            tool_record=tool, asset_root=trial / 'assets',
                            runtime_helper=lock['singularity_helper'] if backend == 'singularity' else None)
                        require(result['status'] == 'passed', 'E_EXECUTION', str(result.get('errors', [])))
                        req = read_json(request)
                        _, data = validate_inputs(req, Path(request).parent)
                        validate_output(req, data, result['outputs']['core'], dest)
                        del data
                        verify_files(case['references'][index]['files'])
                        row['comparison'] = native_bulk(dest, case['references'][index]['path'], case['comparator']['columns'])
                        row['status'] = 'passed'
                    except Exception as exc:
                        row.update(status='failed', code=getattr(exc, 'code', 'E_RECOVERY'), error=str(exc))
                    row['elapsed_seconds'] = time.monotonic() - tick
                    save()
        verify_files(files)
        report['status'] = 'passed_technical_recovery_only' if len(report['runs']) == 4 and all(r['status'] == 'passed' for r in report['runs']) else 'incomplete'
    except Exception as exc:
        report.update(status='blocked', code=getattr(exc, 'code', 'E_RECOVERY'), error=str(exc))
    report.update(ended_utc=datetime.now(timezone.utc).isoformat(), elapsed_seconds_including_wait=time.monotonic() - started)
    save()
    print(report['status'], flush=True)


if __name__ == '__main__':
    main()
