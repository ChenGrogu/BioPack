"""Ownership-checked recovery of an orphan diagnostic; preserve prior records."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from biopack import process
from biopack.common import ROOT, read_json, write_json, require, sha256

base = ROOT / 'artifacts/failure-completion-20261127'
out = base / 'controller-interruption-01'; out.mkdir(exist_ok=False)
audit = read_json(base / 'pycistopic-installed-source-01/receipt.json')
record = dict(status='checking', reason='Diagnostic and delivery Python controller processes no longer present; tool sessions unavailable. Cause not established.',
    detected_utc=datetime.now(timezone.utc).isoformat(), original_scientific_comparisons_changed=False,
    intervention='Developer stops only the diagnostic container identified by image, exact container ID, owner label and output mount',
    files_before={})
paths = [base / name / 'report.json' for name in ('diagnostic-queue-01', 'pycistopic-progress-trace-01', 'portable-delivery-01')]
for path in paths:
    target = out / (path.parent.name + '.before.json'); shutil.copyfile(path, target)
    record['files_before'][str(path)] = sha256(path)
write_json(out / 'receipt.json', record)
with process.runtime_session():
    found = process.run(['docker', 'inspect', audit['container']], capture_output=True, text=True, timeout=30)
    require(found.returncode == 0, 'E_CONTAINER', 'Diagnostic container unavailable for ownership check')
    info = json.loads(found.stdout)[0]
    expected_owner = '537b939979e84522bb190527f7f18b01'
    require(info['Id'] == audit['container'] and info['Config']['Image'] == audit['image_id']
            and info['Config']['Labels'].get('biopack.reference.owner') == expected_owner,
            'E_OWNERSHIP', 'Refuse to stop unrelated container')
    mount = next(m for m in info['Mounts'] if m['Destination'] == '/outputs')
    require(mount['Source'] == process.linux_path(str((base / 'pycistopic-progress-trace-01/output').resolve())),
            'E_OWNERSHIP', 'Output mount does not belong to diagnostic')
    record['container'] = dict(id=info['Id'], owner=expected_owner, image=info['Config']['Image'], state=info['State'])
    write_json(out / 'receipt.json', record)
    stopped = process.run(['docker', 'stop', '--time', '10', info['Id']], capture_output=True, text=True, timeout=45)
    require(stopped.returncode == 0, 'E_CLEANUP', 'Owned container stop failed')
    checked = process.run(['docker', 'ps', '-q', '--filter', 'label=biopack.reference.owner=' + expected_owner],
                          capture_output=True, text=True, timeout=30)
    require(checked.returncode == 0 and not checked.stdout.strip(), 'E_CLEANUP', 'Owned container still active')
record.update(status='stopped_owned_orphan', stopped_utc=datetime.now(timezone.utc).isoformat(), automatic_timeout_confirmed=False)
write_json(out / 'receipt.json', record)
for path in paths:
    doc = read_json(path)
    doc.update(status='interrupted_controller_missing', code='E_CONTROLLER_LOST',
        error='Controller absent and session unavailable; dedicated diagnostic stopped by ownership-checked recovery. Cause not established.',
        recovery_receipt=str(out / 'receipt.json'), recovery_receipt_sha256=sha256(out / 'receipt.json'))
    if path.parent.name == 'pycistopic-progress-trace-01':
        doc.update(completed_scientific_fits=0, analysis_acceptance=False, automatic_timeout_confirmed=False,
                   traces={str(p): sha256(p) for p in (path.parent / 'output').glob('*') if p.is_file()})
    write_json(path, doc)
print(record['status'])
