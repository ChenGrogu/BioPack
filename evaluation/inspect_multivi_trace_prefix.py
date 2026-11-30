"""Read-only, bounded-prefix inspection; never a scientific acceptance test."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import write_json, require


def normalized(value):
    if isinstance(value, dict):
        return {k: normalized(v) for k, v in value.items()
                if k not in ('elapsed_seconds', 'python')}
    if isinstance(value, list):
        return [normalized(v) for v in value]
    return value


def inspect(left, right):
    paths = [Path(left), Path(right)]
    limits = [p.stat().st_size for p in paths]
    hashes = [hashlib.sha256(), hashlib.sha256()]
    sizes = [0, 0]
    count = different = python_different = 0
    first = last = None
    with paths[0].open('rb') as a, paths[1].open('rb') as b:
        while True:
            lines = [a.readline(limits[0]-a.tell()), b.readline(limits[1]-b.tell())]
            if any(not line.endswith(b'\n') for line in lines):
                break  # Concurrent appends and an incomplete tail are outside this snapshot.
            x, y = [json.loads(line) for line in lines]
            for i, line in enumerate(lines):
                hashes[i].update(line); sizes[i] += len(line)
            python_different += x.get('rng', {}).get('python') != y.get('rng', {}).get('python')
            if normalized(x) != normalized(y):
                different += 1
                if first is None:
                    first = dict(index=count, left=x, right=y,
                        differing_keys=[k for k in x.keys() | y.keys()
                            if k != 'elapsed_seconds' and normalized(x.get(k)) != normalized(y.get(k))])
            last = {k:y[k] for k in ('event', 'epoch', 'step')}
            count += 1
    return dict(status='read_only_prefix_observation', compared_events=count,
        differing_events=different, first_difference=first, last_compared_event=last,
        top_level_python_rng_differing_events=python_different,
        ignored_fields=['elapsed_seconds', 'python'],
        compared_prefixes=[dict(path=str(p.resolve()), observed_file_bytes=limit,
            compared_bytes=size, compared_prefix_sha256=h.hexdigest())
            for p, limit, size, h in zip(paths, limits, sizes, hashes)],
        complete_trace_comparison=False, new_scientific_fits=0, analysis_acceptance=False,
        limitation='Compares only the complete shared prefix present at read start; cannot establish final fidelity or acceptance.')


if __name__ == '__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--left', required=True); parser.add_argument('--right', required=True)
    parser.add_argument('--output', required=True); args=parser.parse_args()
    require(not Path(args.output).exists(), 'E_OUTPUT_EXISTS', 'Preserve previous observations')
    result=inspect(args.left, args.right); write_json(Path(args.output), result)
    print(json.dumps({k:result[k] for k in ('compared_events','differing_events','last_compared_event')}))
