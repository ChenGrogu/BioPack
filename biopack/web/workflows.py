"""Operator-registered workflows; HTTP clients cannot supply host manifest paths."""
import os
from pathlib import Path
from biopack.common import read_json, require, sha256


def workflows():
    path = Path(os.environ.get('BIOPACK_WORKFLOW_REGISTRY', Path.home() / '.biopack/workflows.json'))
    if not path.is_file(): return []
    items = read_json(path)['workflows']
    require(len({w['id'] for w in items}) == len(items), 'E_WORKFLOW', 'Duplicate workflow IDs')
    for item in items:
        require(Path(item['manifest']).is_file() and sha256(item['manifest']) == item['manifest_sha256'],
                'E_CHECKSUM', 'Registered workflow manifest changed; operator must re-register')
    return items
