"""Two offline standalone runs on the same complete region-count request.

These delivery checks follow existing queues. They do not rerun the primary
automatic comparison or count as new methods, cohorts or independent references.
"""
from datetime import datetime, timezone
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files
from biopack.validation import validate_inputs, validate_output
from evaluation.experiment_judge import native_bulk
from evaluation.formal_portable_launcher_checks import stop_owned
from evaluation.formal_serial_recovery_v3 import idle

SSD = ROOT / 'artifacts/formal-recovery-20261126'
DELIVERY = Path('D:/BioPack/formal-study-20261125/portable-bulk-atac-complete-01')


def main():
    out = SSD / 'bulk-atac-portable-checks-01'
    out.mkdir(exist_ok=False)
    source = SSD / 'bulk-atac-complete-recovery-03'
    request = source / 'matrices/all_nuclear/request.json'
    req = read_json(request)
    require(all(not Path(d['path']).is_absolute() and '\\' not in d['path'] for d in req['inputs'].values()),
            'E_PATH', 'Byte-identical standalone request must already have portable input paths')
    frozen_paths = [Path(__file__), ROOT / 'biopack/standalone.py', ROOT / 'evaluation/experiment_judge.py',
        ROOT / 'evaluation/formal_portable_launcher_checks.py', DELIVERY / 'delivery-index.json',
        DELIVERY / 'run.py', request, request.parent / 'counts.h5ad', source / 'report.json']
    for method in ('pydeseq2', 'edger'):
        frozen_paths += [DELIVERY / (method + '-atac-biological.bundle.json'),
            source / 'differential/all_nuclear' / method / 'original/reference.tsv']
    files = {str(p): sha256(p) for p in frozen_paths}
    report = dict(status='waiting_for_existing_queues', started_utc=datetime.now(timezone.utc).isoformat(),
        files=files, planned_new_docker_analyses=2, runs=[], new_independent_original_fits=0,
        new_method_families=0, new_cohorts=0, formal_primary_scores_changed=False,
        featurecounts_standalone='not_run_this_check_covers_the_shared_differential_interface',
        native_sif_standalone='not_run_native_executable_unavailable', human_measurements=0)
    def save(): write_json(out / 'report.json', report)
    save()
    start = time.monotonic()
    try:
        gate = SSD / 'portable-launcher-checks-03/report.json'
        while not gate.is_file() or read_json(gate).get('status') not in ('passed_remaining_docker_standalone_only', 'incomplete'):
            require(time.monotonic() - start < 5 * 86400, 'E_UPSTREAM_TIMEOUT', 'Bounded five-day prerequisite wait expired')
            time.sleep(10)
        report['gate_sha256'] = sha256(gate)
        with process.runtime_session():
            for method in ('pydeseq2', 'edger'):
                tick = time.monotonic()
                while True:
                    try:
                        idle()
                        require(shutil.disk_usage(ROOT).free > 3 * 1024**3, 'E_HOST_STORAGE', 'Internal staging reserve required')
                        break
                    except Exception as exc:
                        if getattr(exc, 'code', '') not in ('E_HOST_STORAGE', 'E_ACTIVE_JOB'): raise
                        require(time.monotonic() - tick < 43200, 'E_HOST_TIMEOUT', 'Bounded host wait expired')
                        time.sleep(10)
                verify_files(files)
                bundle = DELIVERY / (method + '-atac-biological.bundle.json')
                require(sha256(DELIVERY / 'run.py') == files[str(ROOT / 'biopack/standalone.py')], 'E_FROZEN', 'Standalone changed')
                target = out / method
                temporary = ROOT / '.runtime/bulk-atac-portable-checks-01' / method
                temporary.mkdir(parents=True, exist_ok=False)
                row = dict(method=method, status='running', runtime='docker', request_sha256=sha256(request),
                    bundle_sha256=sha256(bundle), output=str(target))
                report['runs'].append(row)
                report['status'] = 'running'
                save()
                try:
                    command = ['wsl.exe', '--distribution', process.wsl_distribution(), '--user', 'biopack', '--exec', 'env',
                        'TMPDIR=' + process.linux_path(str(temporary)), 'python3', process.linux_path(str(DELIVERY / 'run.py')),
                        '--bundle', process.linux_path(str(bundle)), '--request', process.linux_path(str(request)),
                        '--runtime', 'docker', '--output', process.linux_path(str(target))]
                    tick = time.monotonic()
                    with (out / (method + '.launcher.log')).open('wb') as log:
                        child = process.Popen(command, stdout=log, stderr=process.STDOUT)
                        try: rc = child.wait(timeout=req['execution']['timeout_seconds'] + 120)
                        except process.TimeoutExpired:
                            child.kill(); child.wait()
                            row['cleanup'] = stop_owned(temporary)
                            raise
                    row.update(returncode=rc, elapsed_seconds=time.monotonic() - tick)
                    result = read_json(target / 'result.json')
                    require(rc == 0 and result['status'] == 'passed', 'E_EXECUTION', 'Standalone analysis failed')
                    _, data = validate_inputs(req, request.parent)
                    validate_output(req, data, result['outputs']['core'], target)
                    columns = ({'effect': 'log2FoldChange', 'statistic': 'stat', 'pvalue': 'pvalue', 'padj': 'padj'}
                               if method == 'pydeseq2' else
                               {'effect': 'logFC', 'statistic': 'F', 'pvalue': 'PValue', 'padj': 'FDR'})
                    row.update(status='passed', comparison=native_bulk(target,
                        source / 'differential/all_nuclear' / method / 'original', columns), result_sha256=sha256(target / 'result.json'))
                except Exception as exc:
                    row.update(status='failed', code=getattr(exc, 'code', 'E_LAUNCHER'), error=str(exc))
                save()
                print(method, row['status'], flush=True)
        verify_files(files)
        report['status'] = 'passed_two_differential_standalone_checks' if all(r['status'] == 'passed' for r in report['runs']) else 'incomplete'
    except Exception as exc:
        report.update(status='incomplete', code=getattr(exc, 'code', 'E_LAUNCHER'), error=str(exc))
    report['ended_utc'] = datetime.now(timezone.utc).isoformat()
    save()
    print(report['status'], flush=True)


if __name__ == '__main__': main()
