"""Read-only readiness audit for the two recovered-method arena increments.

This does not run an analysis, generate adapters or claim new arena acceptance.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.study import verify_files


def main(output):
    target = Path(output).resolve(); require(not target.exists(), 'E_OUTPUT_EXISTS', 'Fresh report required')
    base = ROOT / 'artifacts/failure-completion-20261127/full-replay-01'
    replay = read_json(base / 'report.json'); lock = read_json(base / 'lock.json')
    require(replay['status'] == 'completed_development_replays' and replay['heldout'] is False
            and sha256(base / 'lock.json') == replay['lock_sha256'], 'E_PREREQUISITE', 'Accepted replay missing')
    added_path = Path('D:/BioPack/formal-study-20261125/arena-added-selection-01/lock.json')
    added = read_json(added_path)
    result = dict(status='checking', utc=datetime.now(timezone.utc).isoformat(),
        driver_sha256=sha256(__file__), recovery_report_sha256=sha256(base / 'report.json'),
        added_selection_sha256=sha256(added_path), runs=[], new_analysis_runs=0, new_model_calls=0,
        heldout=False, claim='Read-only source/image/data readiness; scientific execution remains not_run')
    write_json(target, result)
    with process.runtime_session():
        for family, third in [('limma_voom', 'mammary_basal_6'), ('scpred', 'baron_added_donor_4')]:
            row = dict(family=family, status='checking', next_execution='not_run'); result['runs'].append(row)
            try:
                trial = next(r for r in replay['attempts'] if r['case'] == family)
                require(trial['status'] == 'passed' and sha256(trial['external_judge']) == trial['external_judge_sha256'],
                        'E_PREREQUISITE', 'Accepted external verdict changed')
                verdict = read_json(trial['external_judge']); source = Path(trial['output'])
                require(verdict['status'] == verdict['fidelity'] == 'passed' and verdict['budget_compliant']
                        and sha256(source / 'state.json') == verdict['attempt_state_sha256'],
                        'E_PREREQUISITE', 'External fidelity/budget/state evidence incomplete')
                state = read_json(source / 'state.json'); tool = read_json(state['tool'])
                require(not state['human_interventions'] and tool['image'] == state['image_id'],
                        'E_PREREQUISITE', 'Unexpected adapter intervention/image')
                case = next(c for c in lock['cases'] if c['id'] == family)
                methods = [m for m in added['methods'] if m['contract_id'] == case['contract_id']]
                require(len(methods) == 2 and tool['contract_id'] == case['contract_id'],
                        'E_CONTRACT', 'Three matching interface IDs required')
                dataset = next(d for d in added['datasets'] if d['id'] == third)
                verify_files(dataset['files'])
                requests = []
                for raw in [*case['requests'], dataset['request']]:
                    path = Path(raw); req = read_json(path)
                    require(req['contract_id'] == case['contract_id'], 'E_CONTRACT', 'Request interface differs')
                    receipts = {}
                    for desc in req['inputs'].values():
                        actual = (path.parent / desc['path']).resolve()
                        require(sha256(actual) == desc['sha256'], 'E_CHECKSUM', 'Public input changed')
                        receipts[str(actual)] = desc['sha256']
                    requests.append(dict(path=str(path), sha256=sha256(path), input_files=receipts))
                images = []
                for image in dict.fromkeys([state['image_id'], case['native_parent_image_id'], *[m['image_id'] for m in methods]]):
                    checked = process.run(['docker','image','inspect',image,'--format','{{json .Id}}'],
                                          capture_output=True,text=True,timeout=30)
                    require(checked.returncode == 0 and json.loads(checked.stdout) == image,
                            'E_IMAGE', 'Pinned image unavailable: ' + image)
                    images.append(image)
                row.update(status='ready_for_new_development_execution', contract_id=case['contract_id'],
                    baseline_methods=[m['id'] for m in methods], recovered_method=tool['tool_id'],
                    recovered_tool=str(state['tool']), recovered_tool_sha256=sha256(state['tool']),
                    requests=requests, local_image_ids=images, added_dataset=third,
                    planned_new_baseline_runtime_analyses=8, planned_new_third_data_analyses=2,
                    planned_new_independent_native_fits=1, reused_accepted_generated_analyses=4,
                    limitations='Same-study additional donor/compartment; exposed method; not new heldout or independent-cohort evidence')
            except Exception as exc:
                row.update(status='blocked', code=getattr(exc, 'code', 'E_PREFLIGHT'), error=str(exc))
            write_json(target, result)
    result['status'] = 'ready_not_executed' if all(r['status'].startswith('ready_') for r in result['runs']) else 'blocked'
    write_json(target, result); print(result['status'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--output', required=True)
    main(parser.parse_args().output)
