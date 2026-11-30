"""Real full-data OCI/SIF diagnostic for the isolated experimental entrypoint.

Reuses a captured development adapter without changing its scientific code.
No new model generation, heldout success or independent fit is counted.
"""
from pathlib import Path
import copy
import argparse
import difflib
import json
import os
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require
from biopack.execution import run
from biopack.packaging.controller import process as command, convert_sif
from biopack.validation import validate_inputs, validate_output
from experiment_onboarding import experimental_context, schema_only
from experiment_judge import native_bulk


def main(attempt=1, map_runtime_paths=False):
    study = Path('D:/BioPack/formal-study-20261125')
    source = study/'experiment-calibration-03/full'
    state = read_json(source/'state.json')
    require(read_json(source.parent/'full.external-judge.json')['status'] == 'passed', 'E_UPSTREAM', 'Captured development adapter has not passed')
    lock = read_json(study/'experiment-calibration-selection-04/lock.json')
    case = copy.deepcopy(lock['cases'][0]); case['target']['python_environment'] = 'isolated'
    out = study/f'isolated-entrypoint-full-data-{attempt:02d}'; out.mkdir(exist_ok=False)
    os.environ['BIOPACK_JOB_ROOT'] = str(out/'runtime-jobs')
    cap = read_json(source/'capability.json'); cap['python_environment'] = 'isolated'
    generated_path = source/f"repair-{state['winning_attempt']:02d}/generation.json"
    generated = read_json(generated_path); sources = read_json(source/'selected-sources.json')
    if map_runtime_paths:
        # The captured generation was explicitly written for inherited Python.
        # Only its public runtime-root literals are relocated for this diagnostic.
        # This is developer intervention, never an automatic packaging success.
        before = json.dumps(generated, indent=2)
        generated['adapter_python'] = generated['adapter_python'].replace('/opt/biopack/helpers/', '/opt/biopack-isolated/helpers/')
        generated['install_commands'] = [[v.replace('/opt/biopack/sources/', '/opt/biopack-isolated/sources/') for v in cmd] for cmd in generated['install_commands']]
        after = json.dumps(generated, indent=2)
        require(before != after, 'E_DIAGNOSTIC', 'Expected explicit inherited-runtime paths')
        (out/'path-relocation.patch').write_text(''.join(difflib.unified_diff(before.splitlines(True), after.splitlines(True), fromfile='inherited', tofile='isolated')), encoding='utf8')
    write_json(out/'generation.json', generated)
    record = dict(status='running', scope='Transport diagnostic using unchanged earlier development code, not automatic onboarding',
        generated_source_sha256=sha256(generated_path), actual_generation_sha256=sha256(out/'generation.json'),
        original_attempt=str(source), original_algorithm_modified=False,
        developer_intervention='Relocate inherited source/helper path literals to declared isolated runtime root' if map_runtime_paths else None,
        model_calls=0, source_kind='captured_development_generation', independent_fit_count_increment=0,
        requests={p: sha256(p) for p in case['requests']}, references=case['references'],
        driver_sha256=sha256(__file__), runs=[])
    write_json(out/'report.json', record)
    start = time.monotonic()
    try:
        with process.runtime_session():
            base = case['base_image_id']; tag = 'biopack/isolated-bridge-base:'+base.split(':')[1][:16]
            info = json.loads(process.check_output(['docker', 'image', 'inspect', base], text=True, timeout=60))[0]
            require(info['Id'] == base, 'E_IMAGE', 'Base mismatch')
            process.run(['docker', 'tag', base, tag], check=True, timeout=60)
            tool = experimental_context(out/'context', cap, generated, sources, tag, case, 'generic_agent')
            image_tag = f'biopack/isolated-entrypoint-check:full-data-{attempt:02d}'
            record['build'] = command(['docker', 'build', '--progress', 'plain', '-t', image_tag, str(out/'context')], out/'build.log', 1800)
            require(record['build']['returncode'] == 0, 'E_BUILD', 'Isolated bridge build failed')
            info = json.loads(process.check_output(['docker', 'image', 'inspect', image_tag], text=True, timeout=60))[0]
            tool['image'] = info['Id']; record['image_id'] = info['Id']; write_json(out/'tool.json', tool)
            record['artifacts'] = convert_sif(info['Id'], out/'images', dict(sif_builder_image=lock['sif_builder_image'], build_timeout_seconds=1800, sif_tmpfs_mb=4096))
            require(record['artifacts']['sif']['status'] == 'passed', 'E_SIF', 'Native SIF incomplete')
            for runtime in ('docker', 'singularity'):
                for i, request in enumerate(case['requests']):
                    dest = out/f'{runtime}-{i}'; row = dict(runtime=runtime, request=request, request_sha256=sha256(request), output=str(dest), status='not_run')
                    record['runs'].append(row)
                    try:
                        with schema_only(True):
                            result = run(tool['tool_id'], request, dest, runtime,
                                image=info['Id'] if runtime=='docker' else str(out/'images/image.sif'),
                                tool_record=tool, runtime_helper=None if runtime=='docker' else lock['singularity_helper'])
                        require(result['status']=='passed', 'E_EXECUTION', str(result.get('errors', [])))
                        req=read_json(request); _, loaded=validate_inputs(req, Path(request).parent)
                        validate_output(req, loaded, result['outputs']['core'], dest); del loaded
                        row.update(status='passed', comparison=native_bulk(dest, case['references'][i]['path'], case['comparator']['columns']))
                    except Exception as exc:
                        row.update(status='failed', code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
                    write_json(out/'report.json', record); print(runtime, i, row['status'], flush=True)
            record['status']='passed' if len(record['runs'])==4 and all(r['status']=='passed' for r in record['runs']) else 'incomplete'
    except Exception as exc:
        record.update(status='failed', code=getattr(exc, 'code', 'E_DIAGNOSTIC'), error=str(exc))
    record['elapsed_seconds']=time.monotonic()-start; write_json(out/'report.json', record)
    print(record['status'], flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--attempt',type=int,default=1);p.add_argument('--map-runtime-paths',action='store_true');a=p.parse_args()
    main(a.attempt,a.map_runtime_paths)
