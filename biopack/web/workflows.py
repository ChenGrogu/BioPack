"""Operator-registered workflows; HTTP clients cannot supply host manifest paths."""
import os
from pathlib import Path
import yaml
from biopack.common import read_json, require, sha256, resolve


def workflows():
    path = Path(os.environ.get('BIOPACK_WORKFLOW_REGISTRY', Path.home() / '.biopack/workflows.json'))
    if not path.is_file(): return []
    items = read_json(path)['workflows']
    require(len({w['id'] for w in items}) == len(items), 'E_WORKFLOW', 'Duplicate workflow IDs')
    for item in items:
        require(Path(item['manifest']).is_file() and sha256(item['manifest']) == item['manifest_sha256'],
                'E_CHECKSUM', 'Registered workflow manifest changed; operator must re-register')
    return items


def bundle_sif_issue(item, *, verify=False):
    """Check registered bundle assets separately from historical validation.

    Inventory uses file metadata only. Submission rehashes each distinct SIF
    once before any node runs. The node runner still checks its own digest.
    """
    manifest = Path(item['manifest']).resolve()
    node_id = ''
    checked = {}
    try:
        config = yaml.safe_load(manifest.read_text(encoding='utf-8'))
        for node in config['nodes']:
            if 'bundle' not in node:
                continue
            node_id = node['id']
            bundle = resolve(manifest.parent, node['bundle'])
            sif = read_json(bundle)['artifacts']['sif']
            if sif.get('status') != 'passed' or not sif.get('path') or not sif.get('sha256'):
                return {'node': node_id, 'code': 'E_ASSET'}
            image = resolve(bundle.parent, sif['path'])
            if not image.is_file():
                return {'node': node_id, 'code': 'E_ASSET'}
            stat = image.stat()
            if not stat.st_size or (sif.get('size_bytes') is not None and stat.st_size != sif['size_bytes']):
                return {'node': node_id, 'code': 'E_CHECKSUM'}
            if verify:
                key = (stat.st_dev, stat.st_ino) if stat.st_ino else image
                if key not in checked:
                    checked[key] = sha256(image)
                if checked[key] != sif['sha256']:
                    return {'node': node_id, 'code': 'E_CHECKSUM'}
    except (OSError, ValueError, TypeError, KeyError, AttributeError, yaml.YAMLError):
        return {'node': node_id, 'code': 'E_ASSET'}
    return None
