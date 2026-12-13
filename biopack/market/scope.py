"""Select catalogue methods by frozen software identity and device.

The historical catalogue remains available to search and audit. An optional
build-scope.json restricts new installations in one campaign directory.
"""
from pathlib import Path
import hashlib
import json
import re

from .oci import Store, read_json


def load(root):
    root = Path(root)
    path = root / 'build-scope.json'
    if not path.exists():
        if (root / 'selected-plan.json').exists() or (root / 'selected-gpu-plan.json').exists():
            raise ValueError('Missing build-scope.json for a previously restricted market campaign')
        return None
    spec = read_json(path)
    if spec.get('schema_version') != 1 or not spec.get('targets'):
        raise ValueError('Empty or unsupported market build scope')
    raw = (root / 'catalogue.json').read_bytes()
    if hashlib.sha256(raw).hexdigest() != spec.get('catalogue_sha256'):
        raise ValueError('Build scope does not match the frozen catalogue')
    methods = {m['method_id']: m for m in json.loads(raw)['methods']}
    seen = set()
    identities = set()
    for item in spec['targets']:
        key = item['software_id']
        if not re.fullmatch('[0-9a-f]{20}', key) or key in identities:
            raise ValueError('Invalid or duplicate software in build scope')
        identities.add(key)
        if item['devices'] not in (['cpu'], ['gpu'], ['cpu', 'gpu']):
            raise ValueError('Invalid build-scope devices')
        if not item['methods']:
            raise ValueError('Build target has no methods')
        for method in item['methods']:
            mid = method['method_id']
            if mid in seen or mid not in methods or methods[mid]['method_name'] != method['name']:
                raise ValueError('Unknown, renamed or duplicated method in build scope')
            if 'primary_domain' in method and method['primary_domain'] not in methods[mid]['domains']:
                raise ValueError('Primary domain is outside the catalogue method scope')
            seen.add(mid)
    if 'target_images' in spec and summary(spec)['target_images'] != spec['target_images']:
        raise ValueError('Build scope image count changed')
    return spec


def summary(spec):
    targets = spec['targets']
    cpu = sum('cpu' in x['devices'] for x in targets)
    gpu = sum('gpu' in x['devices'] for x in targets)
    return {'name': spec['name'], 'methods': sum(len(x['methods']) for x in targets),
            'software': len(targets), 'cpu_images': cpu, 'gpu_images': gpu,
            'target_images': cpu + gpu}


def select(items, spec, device=None, *, complete=False, sources=None):
    """Retain selected aliases only. Do not choose a replacement source by name."""
    if spec is None:
        return items
    by_key = {item['software_id']: item for item in items}
    result = []
    for target in spec['targets']:
        if device and device not in target['devices']:
            continue
        key = target['software_id']
        if key not in by_key:
            if complete:
                raise ValueError('Selected software identity no longer resolves: ' + key)
            continue
        item = by_key[key]
        identity = item['identity']
        if (hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:20] != key
                or any(target[field] != identity.get(prop) for field, prop in (
                    ('version', 'selected_version'), ('package', 'package'), ('commit', 'commit')
                ) if field in target)):
            raise ValueError('Selected software version or source changed: ' + key)
        wanted = {m['method_id'] for m in target['methods']}
        methods = [m for m in item['methods'] if m['method_id'] in wanted]
        if not methods or (complete and {m['method_id'] for m in methods} != wanted):
            raise ValueError('Selected method no longer matches its software identity: ' + key)
        selected = {**item, 'methods': methods, 'target_devices': target['devices']}
        if item['source'].get('method_id') not in wanted:
            if sources is None:
                raise ValueError('Selected package requires its scoped source record: ' + key)
            selected['source'] = sources[methods[0]['method_id']]
            selected['assets'] = selected['source'].get('assets', [])
        from .install import software_identity
        if software_identity(selected['source']) != identity:
            raise ValueError('Source no longer matches the selected version: ' + key)
        result.append(selected)
    return result


def restrict_one(root, software, gpu):
    spec = load(root)
    if spec is None:
        return software
    allowed = select([software], spec, 'gpu' if gpu else 'cpu')
    if not allowed:
        raise ValueError('Software or device is outside the active market build scope')
    return allowed[0]


def existing(root, key, device):
    """Match previous images by identity and device even if the base tag changed."""
    root = Path(root)
    if not re.fullmatch('[0-9a-f]{20}', key):
        raise ValueError('Invalid scoped software identity')
    found = []
    for folder in (root / 'installations').glob(key + '*'):
        if folder.name != key and not folder.name.startswith(key + '--'):
            continue
        for path in folder.glob('*/attempt.json'):
            row = read_json(path)
            if row.get('software_id') != key or bool(row.get('gpu_requested')) != (device == 'gpu'):
                continue
            if row.get('status') != 'installation_checked':
                continue
            if not all(row.get(k) == 'passed' for k in ('installation', 'offline_probe', 'oci')):
                continue
            if device == 'gpu' and row.get('gpu_execution') != 'passed':
                continue
            receipt = row['oci_receipt']
            store = Store(root / 'oci-store')
            actual = read_json(store.receipt_path(receipt['reference']))
            if (receipt != actual or actual.get('status') != 'passed' or not row.get('image_id')
                    or actual['provenance']['image_id'] != row['image_id']
                    or row['image_id'] not in actual['blobs']):
                raise ValueError('Stored image registration changed: ' + key)
            for identity, size in actual['blobs'].items():
                blob = store.blob(identity)
                if not blob.is_file() or blob.stat().st_size != size:
                    raise ValueError('Stored OCI content missing or truncated: ' + key)
            found.append(row)
    return max(found, key=lambda row: row['started'], default=None)


def remaining(root, items, device):
    spec = load(root)
    if spec is None:
        return items
    return [x for x in select(items, spec, device)
            if existing(root, x['software_id'], device) is None]


def progress(root, spec):
    """Count image receipts only. Method-specific analysis has separate evidence."""
    result = summary(spec)
    for device in ('cpu', 'gpu'):
        result[device + '_installed'] = sum(
            existing(root, item['software_id'], device) is not None
            for item in spec['targets'] if device in item['devices']
        )
    result['installed_images'] = result['cpu_installed'] + result['gpu_installed']
    result['pending_images'] = result['target_images'] - result['installed_images']
    result['stopped_before_next_job'] = (Path(root) / 'STOP').exists()
    return result
