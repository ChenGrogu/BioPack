"""Read-only comparison of captured initial states; never an analysis verdict."""
import argparse
from datetime import datetime, timezone
import itertools
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import read_json, write_json, sha256, require


def compare(source, output):
    source = Path(source)
    output = Path(output)
    output.mkdir(exist_ok=False)
    source_report = source / 'report.json'
    report = read_json(source_report)
    require(report['status'] in ('prefit_diagnostics_complete', 'incomplete_diagnostics'),
            'E_PREREQUISITE', 'Captures must be terminal')
    captures = []
    failures = []
    for row in report['runs']:
        if row['status'] != 'captured_not_analysis':
            failures.append(row)
            continue
        path = Path(row['output']) / 'prefit.json'
        require(sha256(path) == row['capture_sha256'], 'E_CHECKSUM', 'Capture changed')
        data = read_json(path)
        require(data['training_performed'] is False and data['analysis_acceptance'] is False,
                'E_EVIDENCE', 'Capture cannot be a scientific result')
        require(data['mode'] == row['mode'], 'E_EVIDENCE', 'Capture mode mismatch')
        require(set(data['matrices']) == {'rna', 'atac'} and data['initialized_parameters'],
                'E_EVIDENCE', 'Missing initial matrices or parameters')
        require(set(data['rng']) == {'torch', 'numpy', 'python'}, 'E_EVIDENCE', 'Missing RNG state')
        captures.append((row, data))
    pairs = []
    for (left, a), (right, b) in itertools.combinations(captures, 2):
        if left['dataset'] != right['dataset']:
            continue
        parameter_names = sorted(set(a['initialized_parameters']) | set(b['initialized_parameters']))
        differing = [key for key in parameter_names
                     if a['initialized_parameters'].get(key) != b['initialized_parameters'].get(key)]
        matrices = {}
        for modality in ('rna', 'atac'):
            x, y = a['matrices'][modality], b['matrices'][modality]
            matrices[modality] = {key + '_equal': x[key] == y[key]
                                  for key in ('shape', 'obs', 'var', 'physical', 'canonical')}
        pairs.append(dict(
            dataset=left['dataset'], left=left['output'], right=right['output'],
            matrices=matrices, initialized_parameter_differences=differing,
            identical_initialized_parameters=not differing,
            rng_equal={key: a['rng'][key] == b['rng'][key] for key in ('torch', 'numpy', 'python')},
            setting_equal={key: a[key] == b[key] for key in (
                'threads', 'interop_threads', 'deterministic_algorithms', 'float32_matmul_precision', 'scvi_summary')},
            environment_left=a['environment'], environment_right=b['environment'],
        ))
    result = dict(
        status='initial_state_comparison_only', captured_utc=datetime.now(timezone.utc).isoformat(),
        source_report=str(source_report), source_report_sha256=sha256(source_report),
        script_sha256=sha256(__file__), successful_captures=len(captures), failed_captures=failures,
        within_dataset_comparisons=pairs, new_scientific_fits=0, acceptance_changed=False,
        interpretation='Equality concerns only captured pre-training states. Differences identify possible investigation targets; neither establishes the cause of the retained fitted-output failure. No tolerance change, output alignment or scientific pass is performed.',
    )
    write_json(output / 'report.json', result)
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--source', required=True)
    parser.add_argument('--output', required=True)
    args = parser.parse_args()
    result = compare(args.source, args.output)
    print(result['status'], result['successful_captures'], len(result['within_dataset_comparisons']))
