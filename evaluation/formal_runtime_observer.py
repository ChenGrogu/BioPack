"""Read-only sampling of this study's containers; never invent full-run peaks.

Sampling starts now, so existing jobs are left-truncated. Docker stats are
observations, cgroup settings are limits, and requests remain separate evidence.
No container environment, credential, command line or unrelated job is logged.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import psutil
from biopack import process
from biopack.common import read_json, write_json, sha256, require


def utc(): return datetime.now(timezone.utc).isoformat()


def in_scope(info, study):
    root = '/mnt/' + study.drive[0].lower() + study.as_posix()[2:]
    # Mount containment, not an untrusted container name, defines the scope.
    return any(m.get('Source', '').replace('\\', '/').rstrip('/').startswith(root.rstrip('/') + '/')
               for m in info.get('Mounts', []))


def observe(study, out, seconds, interval):
    study, out = Path(study).resolve(), Path(out)
    require(1 <= seconds <= 86400 and 5 <= interval <= 60, 'E_BUDGET', 'Bounded observation budget required')
    out.mkdir(exist_ok=False)
    record = dict(status='running', started_utc=utc(), duration_limit_seconds=seconds, interval_seconds=interval,
        driver_sha256=sha256(__file__), read_only=True, whole_run_peak_memory_claim=False,
        sampling_boundary='Earlier activity is unmeasured. Sample maxima are not continuous peak RSS or whole-run peaks.',
        scientific_workload_parameters_changed=False, samples=0, errors=0, containers={})
    write_json(out / 'report.json', record); start = time.monotonic()
    with process.runtime_session(), (out / 'samples.jsonl').open('x', encoding='utf8') as journal:
        while time.monotonic() - start < seconds:
            sample = dict(timestamp_utc=utc(), containers=[], host_memory_available_bytes=psutil.virtual_memory().available,
                          host_disk_free_bytes={drive:psutil.disk_usage(drive + ':/').free for drive in ('C', 'D', 'E')})
            try:
                p = process.run(['docker', 'ps', '-q'], capture_output=True, text=True, timeout=20)
                require(p.returncode == 0, 'E_RUNTIME_HOST', 'Read-only container inventory failed')
                identifiers = p.stdout.split()
                scoped = []
                if identifiers:
                    p = process.run(['docker', 'inspect', *identifiers], capture_output=True, text=True, timeout=20)
                    # An auto-removed container can disappear between calls.
                    infos = json.loads(p.stdout or '[]')
                    for info in infos:
                        if not in_scope(info, study): continue
                        cid = info['Id']; scoped.append(cid)
                        if cid not in record['containers']:
                            host = info.get('HostConfig', {})
                            record['containers'][cid] = dict(image_id=info['Image'], first_observed_utc=sample['timestamp_utc'],
                                container_started_at=info.get('State', {}).get('StartedAt'),
                                measurement_coverage='sampled_from_first_observation_only',
                                configured_limits={k:host.get(k) for k in ('Memory', 'MemorySwap', 'NanoCpus', 'CpuQuota', 'CpuPeriod', 'ShmSize')},
                                configured_network_mode=host.get('NetworkMode'),
                                writable_rootfs=not host.get('ReadonlyRootfs', False),
                                samples=0)
                if scoped:
                    p = process.run(['docker', 'stats', '--no-stream', '--format', '{{json .}}', *scoped], capture_output=True, text=True, timeout=25)
                    for line in p.stdout.splitlines():
                        raw = json.loads(line)
                        cid = next((x for x in scoped if x.startswith(raw.get('ID', raw.get('Container', '')))), None)
                        if cid is None: continue
                        # These are Docker's published counters/units; don't
                        # silently convert cache-adjusted memory to process RSS.
                        sample['containers'].append(dict(container_id=cid, **{k:raw.get(k) for k in ('CPUPerc', 'MemUsage', 'MemPerc', 'PIDs', 'BlockIO', 'NetIO')}))
                        record['containers'][cid]['samples'] += 1
            except Exception as exc:
                sample['observation_error'] = dict(code=getattr(exc, 'code', 'E_OBSERVER'), error=str(exc))
                record['errors'] += 1
            journal.write(json.dumps(sample) + '\n'); journal.flush()
            record['samples'] += 1; record['last_sample_utc'] = sample['timestamp_utc']; write_json(out / 'report.json', record)
            # This is a single bounded experimental recorder, not a recurring
            # external automation. A local stop marker ends it without touching jobs.
            if (out / 'stop.requested').exists(): record['status'] = 'stopped_by_marker'; break
            time.sleep(min(interval, max(0, seconds - (time.monotonic() - start))))
    if record['status'] == 'running': record['status'] = 'completed_sampling_budget'
    record.update(ended_utc=utc(), samples_sha256=sha256(out / 'samples.jsonl'), elapsed_seconds=time.monotonic() - start)
    write_json(out / 'report.json', record)


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--study', type=Path, required=True); p.add_argument('--output', type=Path, required=True)
    p.add_argument('--seconds', type=int, default=86400); p.add_argument('--interval', type=int, default=30)
    a = p.parse_args(); observe(a.study, a.output, a.seconds, a.interval)
