"""Summarize recorded Docker samples without estimating missing run peaks.

Read-only reporting: each observer/container pair remains separate because
overlapping observers are not additional independent executions.
"""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack.common import ROOT, read_json, write_json, sha256, require

UNITS = {'B': 1, 'kB': 1000, 'KB': 1000, 'MB': 1000**2, 'GB': 1000**3,
         'TB': 1000**4, 'KiB': 1024, 'MiB': 1024**2, 'GiB': 1024**3, 'TiB': 1024**4}


def size_bytes(value):
    if value is None:
        return None
    match = re.fullmatch(r'\s*([0-9]+(?:\.[0-9]+)?)\s*([A-Za-z]+)\s*', value)
    require(match and match[2] in UNITS, 'E_UNITS', 'Unrecognized recorded Docker size: '+str(value))
    return float(match[1]) * UNITS[match[2]]


def read_samples(content):
    # A running observer may be halfway through its final append. Preserve
    # the bytes but exclude only the incomplete last line from calculations.
    lines = content.splitlines(keepends=True)
    partial = bool(lines and not lines[-1].endswith(b'\n'))
    if partial:
        lines = lines[:-1]
    rows = [json.loads(line) for line in lines if line.strip()]
    return rows, partial


def summarize(observer, manifest, samples):
    grouped = {}
    for sample in samples:
        for raw in sample.get('containers', []):
            grouped.setdefault(raw['container_id'], []).append((sample['timestamp_utc'], raw))
    rows = []
    for cid, points in sorted(grouped.items()):
        meta = manifest.get('containers', {}).get(cid, {})
        limits = meta.get('configured_limits', {})
        memories, cpus = [], []
        for _, raw in points:
            if raw.get('MemUsage'):
                memories.append(size_bytes(raw['MemUsage'].split('/')[0]))
            if raw.get('CPUPerc') is not None:
                require(re.fullmatch(r'[0-9]+(?:\.[0-9]+)?%', raw['CPUPerc']), 'E_UNITS', 'Invalid CPU percent')
                cpus.append(float(raw['CPUPerc'][:-1]))
        times = sorted(t for t, _ in points)
        rows.append(dict(observer=observer, container_id=cid, image_id=meta.get('image_id'),
            container_started_at=meta.get('container_started_at'), first_sample_utc=times[0], last_sample_utc=times[-1],
            observed_sample_count=len(points), max_observed_docker_memory_bytes=max(memories) if memories else None,
            max_observed_cpu_percent=max(cpus) if cpus else None,
            configured_memory_bytes=limits.get('Memory'), configured_memory_swap_bytes=limits.get('MemorySwap'),
            configured_nano_cpus=limits.get('NanoCpus'), configured_cpu_quota=limits.get('CpuQuota'),
            configured_cpu_period=limits.get('CpuPeriod'), configured_shm_bytes=limits.get('ShmSize'),
            configured_network_mode=meta.get('configured_network_mode'), writable_rootfs=meta.get('writable_rootfs'),
            whole_run_peak_rss_bytes=None, integrated_cpu_seconds=None,
            interpretation='Sample maxima only; Docker memory is not process RSS. No integration or speed comparison.'))
    return rows


def collect(observers, output):
    output.mkdir(parents=True, exist_ok=False)
    snapshots = output/'snapshots'; snapshots.mkdir()
    records, rows = [], []
    for index, folder in enumerate(observers):
        require(folder.is_dir(), 'E_INPUT_MISSING', 'Observer missing: '+str(folder))
        destination = snapshots/str(index); destination.mkdir()
        content = (folder/'samples.jsonl').read_bytes()
        (destination/'samples.jsonl').write_bytes(content)
        (destination/'report.json').write_bytes((folder/'report.json').read_bytes())
        manifest = read_json(destination/'report.json')
        samples, partial = read_samples(content)
        rows.extend(summarize(str(folder), manifest, samples))
        records.append(dict(observer=str(folder), status=manifest['status'],
            captured_report_sha256=sha256(destination/'report.json'), captured_samples_sha256=sha256(destination/'samples.jsonl'),
            complete_sample_lines=len(samples), incomplete_final_line_excluded=partial,
            observation_errors=sum('observation_error' in s for s in samples),
            min_observed_host_available_memory_bytes=min((s['host_memory_available_bytes'] for s in samples), default=None),
            min_observed_disk_free_bytes={d: min((s['host_disk_free_bytes'][d] for s in samples), default=None) for d in ('C','D','E')}))
    if rows:
        with (output/'container-samples.tsv').open('w', encoding='utf8', newline='') as stream:
            writer=csv.DictWriter(stream, fieldnames=list(rows[0]), delimiter='\t'); writer.writeheader(); writer.writerows(rows)
    record = dict(status='recorded_samples_summarized_not_final_acceptance', captured_utc=datetime.now(timezone.utc).isoformat(),
        driver_sha256=sha256(__file__), sources=records, containers=rows,
        observed_unique_container_ids=len({r['container_id'] for r in rows}),
        independent_scientific_execution_count=None, actual_full_run_peaks=None, monetary_cost=None,
        limitations=['Observation windows can miss the beginning/end and transient peaks',
                     'Overlapping observers can record the same container; do not sum rows as executions',
                     'Stopped or failed containers remain included; current samples do not determine scientific success',
                     'Configured limits are separate from samples and from requested job resources',
                     'CPU percentages may exceed100 for multicore use; rounded Docker counters are not exact RSS'])
    write_json(output/'report.json', record)
    return record


if __name__ == '__main__':
    parser=argparse.ArgumentParser(); parser.add_argument('--label', required=True)
    parser.add_argument('--observer', action='append', type=Path, required=True); args=parser.parse_args()
    require(re.fullmatch('[A-Za-z0-9_-]{1,60}', args.label), 'E_PATH', 'Safe new snapshot label required')
    target=ROOT/'artifacts/formal-recovery-20261126'/('resource-summary-'+args.label)
    result=collect(args.observer, target)
    print(json.dumps(dict(path=str(target), status=result['status'], observed_containers=result['observed_unique_container_ids'])))
