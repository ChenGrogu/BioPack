"""New development calibration after equal public-output documentation repair."""
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack import process
from experiment_freeze import freeze

STUDY = Path('D:/BioPack/formal-study-20261125')


def main():
    previous = STUDY/'experiment-calibration-selection-03'
    for arm in ('full', 'generic_agent', 'no_internal_semantic_checks'):
        require((STUDY/'experiment-calibration-03'/(arm+'.external-judge.json')).is_file(),
                'E_UPSTREAM', 'Finish and preserve every previous judge before next calibration')
    selection = STUDY/'experiment-calibration-selection-04'; selection.mkdir(exist_ok=False)
    manifest = read_json(previous/'manifest.json')
    manifest['development_change'] = dict(prior=str(previous), prior_lock_sha256=sha256(previous/'lock.json'),
        reason='Complete already implemented output fields, give identical public-output documentation to Generic/Full/ablation, freeze this document, clarify relative core paths. No validator, reference or tolerance changes.',
        all_previous_attempts_preserved=True, heldout=False, budgets_unchanged=True,
        source_request_reference_unchanged=True)
    write_json(selection/'manifest.json', manifest)
    frozen = freeze(selection/'manifest.json', selection/'lock.json'); print(frozen, flush=True)
    output = STUDY/'experiment-calibration-04'; output.mkdir(exist_ok=False)
    arms = ('generic_agent', 'full', 'no_internal_semantic_checks')
    write_json(output/'execution-order.json', dict(arms=arms, fixed_before_execution=True,
        reason='Rotate development calibration order; not randomized formal heldout evidence',
        protocol_sha256=sha256(selection/'lock.json'), driver_sha256=sha256(__file__)))
    for arm in arms:
        common = ['--lock', str(selection/'lock.json'), '--case', 'edger_development']
        cmd = [sys.executable, '-X', 'utf8', str(ROOT/'evaluation/experiment_supervisor.py'),
               *common, '--arm', arm, '--output', str(output/arm)]
        result = process.run(cmd, timeout=7500)
        require(result.returncode == 0, 'E_SUPERVISOR', 'Supervisor itself failed; inspect preserved output')
        cmd = [sys.executable, '-X', 'utf8', str(ROOT/'evaluation/experiment_judge.py'),
               *common, '--attempt', str(output/arm), '--output', str(output/(arm+'.external-judge.json'))]
        result = process.run(cmd, timeout=600)
        require(result.returncode == 0, 'E_JUDGE', 'External judge process failed')
        judged = read_json(output/(arm+'.external-judge.json'))
        print(arm, judged['status'], judged.get('code'), flush=True)


if __name__ == '__main__': main()
