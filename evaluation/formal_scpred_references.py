"""Independent scPred references, frozen before any held-out adapter generation."""
from pathlib import Path
import shutil
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require


def main(attempt=1, environment=3):
    study = Path('D:/BioPack/formal-study-20261125')
    build = read_json(study/f'scpred-reference-environment-{environment:02d}/receipt.json')
    require(build['status'] == 'passed', 'E_UPSTREAM', 'Native environment incomplete')
    out = study/f'scpred-original-references-{attempt:02d}'
    out.mkdir(exist_ok=False)
    code = out/'code'; code.mkdir()
    for name in ('scpred_original.py', 'scpred_original.R', 'scpred_compare.py'):
        shutil.copyfile(ROOT/'evaluation'/name, code/name)
    requests = [study/'annotation-data-02/method-inputs'/name/'request.json'
                for name in ('muraro_all_donors', 'segerstolpe_all_donors')]
    write_json(out/'protocol.json', dict(image_id=build['image_id'], source_commit=build['source_commit'],
        reference_files={str(p): sha256(p) for p in code.iterdir()},
        requests={str(p): sha256(p) for p in requests}, driver_sha256=sha256(__file__),
        limits=dict(cpus=1, memory_mb=4096, timeout_seconds=3600),
        rtol=1e-6, atol=1e-8, labels_and_abstention='exact',
        generated_adapter_exists=False, evaluator_only=True, query_labels_mounted=False,
        environment_attempt=environment, previous_attempts_preserved=True,
        procedure='Already log-normalized input, no second normalization; reference dispersion HVG 2000, PCA 50, scPred getFeatureSpace fdr sig=1, radial SVM CV5 tuneLength3 ROC, Harmony20, threshold0.55, request seed'))
    rows = []
    with process.runtime_session():
        for request in requests:
            dest = out/request.parent.name; dest.mkdir()
            start = time.monotonic()
            row = dict(dataset=request.parent.name, output=str(dest), status='not_run')
            cmd = ['docker', 'run', '--rm', '--network', 'none', '--read-only', '--user', '65532:65532',
                   '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--cpus', '1', '--memory', '4096m',
                   '--tmpfs', '/tmp:rw,size=128m', '-e', 'HOME=/tmp', '-e', 'OPENBLAS_NUM_THREADS=1', '-e', 'OMP_NUM_THREADS=1']
            for src, target, ro in [(request.parent, '/inputs', True), (code, '/reference', True), (dest, '/outputs', False)]:
                cmd += ['--mount', f'type=bind,source={src},target={target}' + (',readonly' if ro else '')]
            cmd += ['--entrypoint', 'python', build['image_id'], '/reference/scpred_original.py', '/inputs/request.json', '/outputs']
            row['command'] = cmd
            try:
                with (dest/'runtime.log').open('w', encoding='utf8') as log:
                    r = process.run(cmd, stdout=log, stderr=process.STDOUT, timeout=3600)
                row['returncode'] = r.returncode
                require(r.returncode == 0, 'E_REFERENCE', 'Native scPred failed; see runtime.log')
                receipt = read_json(dest/'receipt.json')
                require(receipt['status'] == 'passed', 'E_REFERENCE', 'Native reference incomplete')
                row.update(status='passed', receipt=receipt, reference_sha256=sha256(dest/'reference.tsv'))
            except Exception as exc:
                row.update(status='failed', code=getattr(exc, 'code', 'E_REFERENCE'), error=str(exc))
            row['elapsed_seconds'] = time.monotonic()-start
            rows.append(row); write_json(out/'report.json', dict(status='running', runs=rows))
            print(row['dataset'], row['status'], flush=True)
    write_json(out/'report.json', dict(status='passed' if all(r['status']=='passed' for r in rows) else 'incomplete',
        runs=rows, formal_onboarding='not_started', generated_adapter='not_run'))


if __name__ == '__main__':
    import argparse
    p=argparse.ArgumentParser();p.add_argument('--attempt',type=int,default=1);p.add_argument('--environment',type=int,default=3)
    a=p.parse_args();main(a.attempt,a.environment)
