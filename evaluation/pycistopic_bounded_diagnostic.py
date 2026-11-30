"""Prospective complete-input diagnosis; uses independently enforced deadline."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from evaluation.failure_diagnostics_20261127 import command, PYCI, SSD
from evaluation.bounded_native_container import run
from evaluation.formal_serial_recovery_v3 import idle


def main(output, seconds):
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    code = out / 'code'; code.mkdir()
    for source in [ROOT / 'evaluation/pycistopic_original.py', ROOT / 'evaluation/pycistopic_stage_trace.py']:
        shutil.copyfile(source, code / source.name)
    guard = ROOT / 'artifacts/failure-completion-20261127/container-deadline-runtime-01/report.json'
    proof = read_json(guard)
    require(proof['status'] == 'passed' and proof['image_id'] == PYCI, 'E_PREREQUISITE', 'Inner timer not verified on this image')
    source = read_json(SSD / 'pycistopic-original-references-06/report.json')['runs'][0]
    inputs = Path(source['output']) / 'inputs'
    require(sha256(inputs / 'atac_binary.h5ad') == source['input_staging']['sha256'], 'E_CHECKSUM', 'Full input changed')
    require(sha256(inputs / 'atac_request.json') == source['request_sha256'], 'E_CHECKSUM', 'Original request changed')
    work = out / 'work'; work.mkdir(); target = out / 'output'; target.mkdir()
    files = [Path(__file__), ROOT / 'evaluation/bounded_native_container.py',
             ROOT / 'evaluation/native_container.py', ROOT / 'evaluation/failure_diagnostics_20261127.py', *code.iterdir()]
    write_json(out / 'protocol.json', dict(files={str(p): sha256(p) for p in files}, image_id=PYCI,
        request_sha256=source['request_sha256'], input_sha256=source['input_staging']['sha256'],
        complete_input=True, n_iter=150, inner_deadline_seconds=seconds, profiler_enabled=False,
        observations='Original functions wrapped at entry/return; periodic faulthandler stacks; no formula changes',
        deadline_verification_sha256=sha256(guard), primary_experiment_changed=False, packaging_acceptance=False))
    row = dict(status='running', started_utc=datetime.now(timezone.utc).isoformat(), completed_scientific_fits=0,
               analysis_acceptance=False, protocol_sha256=sha256(out / 'protocol.json'))
    write_json(out / 'report.json', row); tick = time.monotonic()
    try:
        idle()
        cmd = command(PYCI, inputs, code, inputs, target, work, 24576, 2, '/opt/reference-env/bin/python',
            'pycistopic_stage_trace.py', ['/inputs/atac_request.json', '/outputs'], dict(OMP_NUM_THREADS=1, OPENBLAS_NUM_THREADS=1))
        with process.runtime_session(), (out / 'runtime.log').open('w', encoding='utf8') as log:
            result = run(cmd, log, seconds, row)
        require(result.returncode == 0, 'E_REFERENCE', 'Diagnostic original execution failed')
        receipt = read_json(target / 'receipt.json')
        require(receipt['status'] == 'passed', 'E_REFERENCE', 'No complete native receipt')
        row.update(status='native_fit_completed_not_packaging_acceptance', completed_scientific_fits=1)
    except Exception as exc:
        row.update(status='bounded_observation_stopped' if getattr(exc, 'code', '') == 'E_TIMEOUT' else 'failed',
                   code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
    row.update(elapsed_seconds=time.monotonic() - tick, ended_utc=datetime.now(timezone.utc).isoformat(),
               traces={str(p): sha256(p) for p in target.glob('*') if p.is_file()})
    write_json(out / 'report.json', row); print(row['status'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--output', required=True)
    parser.add_argument('--seconds', type=int, default=600); args = parser.parse_args()
    main(args.output, args.seconds)
