"""Idle-only WSL memory adjustment, with unchanged images and user-job guards.

WSL2 .wslconfig is a user-wide setting. Only the selected project distro may be
running before shutdown; other distros are never started or terminated here.
"""
from datetime import datetime, timezone
from pathlib import Path
import json
import os
import re
import sqlite3
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, sha256, require

SSD = ROOT / 'artifacts/formal-recovery-20261126'
TARGET = 'BioPack-Annotation-20261125'


def memory_configuration(text):
    newline = '\r\n' if '\r\n' in text else '\n'
    lines = text.splitlines(keepends=True)
    sections = [i for i, line in enumerate(lines) if line.strip().lower() == '[wsl2]']
    require(len(sections) == 1, 'E_CONFIG', 'Expected one explicit WSL2 section')
    first = sections[0]
    end = next((i for i in range(first + 1, len(lines)) if lines[i].lstrip().startswith('[')), len(lines))
    entries = [i for i in range(first + 1, end) if re.match(r'^\s*memory\s*=', lines[i], re.I)]
    require(len(entries) <= 1, 'E_CONFIG', 'Ambiguous existing memory setting')
    if entries:
        lines[entries[0]] = 'memory=24GB' + newline
    else:
        if not lines[first].endswith(('\r', '\n')): lines[first] += newline
        lines.insert(first + 1, 'memory=24GB' + newline)
    return ''.join(lines)


def no_user_jobs():
    database = Path('D:/BioPack/web-console/jobs.sqlite3')
    require(database.is_file(), 'E_USER_JOBS', 'Cannot verify existing web jobs')
    with sqlite3.connect(database.as_uri() + '?mode=ro', uri=True) as connection:
        counts = dict(connection.execute('SELECT status,COUNT(*) FROM jobs GROUP BY status'))
    require(set(counts) <= {'passed', 'partial', 'failed', 'blocked', 'cancelled'}, 'E_USER_JOBS', 'A web job may still be active; do not restart')
    return counts


def docker_json(template):
    result = process.run(['docker', 'info', '--format', template], capture_output=True, text=True, timeout=45)
    require(result.returncode == 0, 'E_RUNTIME_HOST', 'Docker information unavailable')
    return json.loads(result.stdout)


def main():
    out = SSD / 'runtime-memory-recovery-01'; out.mkdir(exist_ok=False)
    record = dict(status='waiting_for_all_current_container_analyses', driver_sha256=sha256(__file__),
        setting_scope='User-wide WSL2 VM memory cap; no unrelated distro may be running', requested_memory='24GB',
        preserves='Existing source, images, jobs, parameters and previous failures', scientific_fits_modified=False)
    write_json(out / 'report.json', record); start = time.monotonic()
    gates = [SSD / 'multiome-analysis-recovery-03/analysis/report.json', SSD / 'fragment-atac-content-audit-02/report.json', SSD / 'atac-sif-recovery-03/report.json']
    try:
        while not all(p.exists() and read_json(p)['status'] in ('passed', 'failed', 'incomplete', 'blocked') for p in gates):
            require(time.monotonic() - start < 21600, 'E_UPSTREAM_TIMEOUT', 'Idle maintenance window did not occur within six hours')
            time.sleep(10)
        record['upstream'] = {str(p): dict(status=read_json(p)['status'], sha256=sha256(p)) for p in gates}
        require(process.wsl_distribution() == TARGET, 'E_RUNTIME_HOST', 'Selected runtime differs; no global restart')
        record['web_status_counts'] = no_user_jobs()
        # Finish the bounded observer normally before closing the VM.
        (SSD / 'runtime-observation-02/stop.requested').write_text('Completed current batch; idle memory maintenance\n')
        wait = time.monotonic()
        while read_json(SSD / 'runtime-observation-02/report.json')['status'] == 'running':
            require(time.monotonic() - wait < 90, 'E_OBSERVER', 'Observer has not closed its runtime session')
            time.sleep(3)
        with process.runtime_session():
            active = process.run(['docker', 'ps', '-q'], capture_output=True, text=True, timeout=30)
            require(active.returncode == 0 and not active.stdout.strip(), 'E_ACTIVE_JOB', 'An analysis/container remains active; do not restart')
            record['before_memory_bytes'] = docker_json('{{json .MemTotal}}')
            images = process.run(['docker', 'image', 'ls', '-q', '--no-trunc'], capture_output=True, text=True, timeout=45)
            require(images.returncode == 0, 'E_IMAGE', 'Cannot preserve image inventory')
            before_ids = sorted(set(images.stdout.split())); record['before_image_ids'] = before_ids
        running = process.run(['wsl.exe', '--list', '--running', '--quiet'], capture_output=True, timeout=30)
        require(running.returncode == 0, 'E_RUNTIME_HOST', 'Cannot inspect running WSL distributions')
        raw = running.stdout
        names = raw.decode('utf-16-le' if b'\x00' in raw else 'utf-8').lstrip('\ufeff').splitlines()
        names = [n.strip() for n in names if n.strip()]
        require(names == [TARGET], 'E_UNRELATED_RUNTIME', 'Refuse shutdown when another WSL distribution is running')
        record['running_distributions_before'] = names
        record['web_status_counts_rechecked'] = no_user_jobs()
        config = Path.home() / '.wslconfig'
        original = config.read_bytes(); expected = sha256(config)
        changed = memory_configuration(original.decode('utf8')).encode('utf8')
        backup = ROOT / '.runtime/memory-recovery-20261126'
        backup.mkdir(exist_ok=False)
        (backup / 'wslconfig.before').write_bytes(original)
        replacement = config.with_name('.wslconfig.biopack-memory-20261126.tmp')
        require(not replacement.exists(), 'E_OUTPUT_EXISTS', 'Replacement file already exists')
        replacement.write_bytes(changed)
        require(sha256(config) == expected, 'E_CONFIG_CHANGED', 'WSL settings changed concurrently')
        os.replace(replacement, config)
        record.update(status='restarting_idle_selected_runtime', previous_config_sha256=expected,
            config_sha256=sha256(config), previous_config_backup=str(backup / 'wslconfig.before'),
            only_setting_changed='memory=24GB; swap, network, idle and other settings preserved')
        write_json(out / 'report.json', record)
        stopped = process.run(['wsl.exe', '--shutdown'], capture_output=True, timeout=60)
        require(stopped.returncode == 0, 'E_RUNTIME_HOST', 'Idle WSL shutdown failed; settings backup retained')
        record['shutdown_returncode'] = stopped.returncode
        # Starting only the exact previously selected healthy project distro.
        with process.runtime_session():
            wait = time.monotonic()
            while True:
                ready = process.run(['docker', 'info', '--format', '{{json .MemTotal}}'], capture_output=True, text=True, timeout=45)
                if ready.returncode == 0: break
                require(time.monotonic() - wait < 180, 'E_RUNTIME_HOST', 'Selected Docker backend did not become ready')
                time.sleep(5)
            record['after_memory_bytes'] = json.loads(ready.stdout)
            require(record['after_memory_bytes'] >= 22 * 1024**3, 'E_HOST_MEMORY', 'VM memory setting did not take effect')
            images = process.run(['docker', 'image', 'ls', '-q', '--no-trunc'], capture_output=True, text=True, timeout=45)
            require(images.returncode == 0, 'E_IMAGE', 'New image inventory failed')
            record['after_image_ids'] = sorted(set(images.stdout.split()))
            require(record['after_image_ids'] == before_ids, 'E_IMAGE', 'Image inventory changed across maintenance')
            record['server_version'] = docker_json('{{json .ServerVersion}}')
        record.update(status='passed', image_ids_unchanged=True, completed_utc=datetime.now(timezone.utc).isoformat())
    except Exception as exc:
        record.update(status='blocked', code=getattr(exc, 'code', 'E_MAINTENANCE'), error=str(exc))
    write_json(out / 'report.json', record)
    print(record['status'], flush=True)


if __name__ == '__main__':
    main()
