"""Full-input native feasibility observation with retained container exit state."""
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
from evaluation.bounded_native_container_v2 import run
from evaluation.formal_serial_recovery_v3 import idle
from biopack.study import verify_files


def main(output, seconds, deadline_proof):
    out = Path(output).resolve(); out.mkdir(parents=True, exist_ok=False)
    code = out / 'code'; code.mkdir()
    for source in [ROOT / 'evaluation/pycistopic_original.py', ROOT / 'evaluation/pycistopic_stage_trace.py']:
        shutil.copyfile(source, code / source.name)
    proof = read_json(deadline_proof)
    require(proof['status'] == 'passed' and proof['image_id'] == PYCI,
            'E_PREREQUISITE', 'Retained-state timer not verified on this image')
    source = read_json(SSD / 'pycistopic-original-references-06/report.json')['runs'][0]
    inputs = Path(source['output']) / 'inputs'
    require(sha256(inputs / 'atac_binary.h5ad') == source['input_staging']['sha256'], 'E_CHECKSUM', 'Full input changed')
    require(sha256(inputs / 'atac_request.json') == source['request_sha256'], 'E_CHECKSUM', 'Original request changed')
    requested = read_json(inputs / 'atac_request.json')['execution']
    work = out / 'work'; work.mkdir(); target = out / 'output'; target.mkdir()
    files = {str(p): sha256(p) for p in [Path(__file__), ROOT / 'evaluation/bounded_native_container_v2.py',
        ROOT / 'evaluation/bounded_native_container.py', ROOT / 'evaluation/native_container.py',
        ROOT / 'evaluation/failure_diagnostics_20261127.py', Path(deadline_proof), *code.iterdir()]}
    write_json(out / 'protocol.json', dict(files=files, image_id=PYCI,
        request_sha256=source['request_sha256'], input_sha256=source['input_staging']['sha256'],
        complete_input=True, n_iter=150, inner_deadline_seconds=seconds, profiler_enabled=False,
        requested_execution=requested,
        actual_container_limits=dict(cpus=2, memory_mb=24576, network=False,
                                     wall_deadline_seconds=seconds, native_cgs_model_cpus=1),
        budget_scope='New native feasibility observation; changing its wall limit never changes the frozen request or formal study budget.',
        observations='Original functions wrapped at entry/return; periodic stacks; no formula changes',
        primary_experiment_changed=False, packaging_acceptance=False,
        rationale='600s stage probe stayed in initialization; new prospective feasibility budget, not an overwritten attempt'))
    row = dict(status='running', started_utc=datetime.now(timezone.utc).isoformat(), completed_scientific_fits=0,
               analysis_acceptance=False, requested_execution=requested,
               prospective_container_deadline_seconds=seconds, protocol_sha256=sha256(out / 'protocol.json'))
    write_json(out / 'report.json', row); tick = time.monotonic()
    try:
        idle(); verify_files(files)
        cmd = command(PYCI, inputs, code, inputs, target, work, 24576, 2, '/opt/reference-env/bin/python',
            'pycistopic_stage_trace.py', ['/inputs/atac_request.json', '/outputs'], dict(OMP_NUM_THREADS=1, OPENBLAS_NUM_THREADS=1))
        with process.runtime_session(), (out / 'runtime.log').open('w', encoding='utf8') as log:
            result = run(cmd, log, seconds, row)
        require(result.returncode == 0, 'E_REFERENCE', 'Original execution failed')
        receipt = read_json(target / 'receipt.json')
        require(receipt['status'] == 'passed', 'E_REFERENCE', 'No complete native receipt')
        row.update(status='native_fit_completed_not_packaging_acceptance', completed_scientific_fits=1)
    except Exception as exc:
        row.update(status='bounded_observation_stopped' if getattr(exc, 'code', '') == 'E_TIMEOUT' else 'failed',
                   code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
    row.update(elapsed_seconds=time.monotonic() - tick, ended_utc=datetime.now(timezone.utc).isoformat(),
               traces={str(p): sha256(p) for p in target.glob('*') if p.is_file()},
               runtime_log_sha256=sha256(out / 'runtime.log') if (out / 'runtime.log').is_file() else None)
    write_json(out / 'report.json', row); print(row['status'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--output', required=True)
    parser.add_argument('--seconds', type=int, required=True); parser.add_argument('--deadline-proof', required=True)
    args = parser.parse_args(); main(args.output, args.seconds, args.deadline_proof)
