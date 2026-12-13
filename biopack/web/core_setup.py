"""Prepare a missing Docker base in a remote workspace. Never build a checkout."""
from pathlib import Path
import re
import threading
import uuid

from biopack import process
from biopack.common import ROOT, BioPackError, read_json, require, write_json


def inspect(tag):
    result = process.run(['docker', 'image', 'inspect', '--format', '{{.Id}}', tag],
                         capture_output=True, text=True, timeout=30)
    if result.returncode:
        require('no such image' in result.stderr.lower() or 'no such object' in result.stderr.lower(),
                'E_RUNTIME_HOST', 'Docker image check failed')
        return None
    require(re.fullmatch(r'sha256:[0-9a-f]{64}', result.stdout.strip()),
            'E_RUNTIME_HOST', 'Docker did not return an image identity')
    return result.stdout.strip()


def ensure_core(root):
    # Only the packaged resources are a valid build context. The venv, storage
    # directory and connection record must stay outside that context.
    resources = Path(__file__).resolve().parents[1] / '_resources'
    require(ROOT == resources and resources.is_dir() and not resources.is_symlink(),
            'E_CORE_CONTEXT', 'A clean installed wheel is required')
    original = 'biopack/core:0.1.0'
    image = inspect(original)
    if image:
        return {'status': 'ready', 'tag': original, 'image_id': image, 'source': 'existing'}
    record = root / 'core.json'
    if record.exists():
        old = read_json(record)
        if (re.fullmatch('biopack/core:studio-[a-f0-9]{32}', old['tag'])
                and old.get('image_id') and inspect(old['tag']) == old['image_id']):
            return old
    attempt = uuid.uuid4().hex
    tag = 'biopack/core:studio-' + attempt
    log = root / ('core-' + attempt + '.log')
    with log.open('xb') as stream:
        result = process.run(['docker', 'build', '-f', str(resources/'runtimes/Dockerfile'),
                              '-t', tag, str(resources)], stdout=stream, stderr=process.STDOUT, timeout=1800)
    require(result.returncode == 0, 'E_CORE_BUILD', 'Docker base build failed')
    image = inspect(tag)
    require(image, 'E_CORE_BUILD', 'Built image is missing')
    status = {'status': 'ready', 'tag': tag, 'image_id': image, 'source': 'built', 'log': log.name}
    write_json(record, status)
    return status


def prepare(app, root):
    app.state.core_setup = {'status': 'building'}

    def build():
        try:
            status = ensure_core(root / '.biopack-remote')
            app.state.workbench.config['base_image'] = status['tag']
            app.state.core_setup = status
        except (OSError, ValueError, KeyError, TypeError, BioPackError, process.SubprocessError) as exc:
            app.state.core_setup = {'status': 'failed', 'code': getattr(exc, 'code', 'E_CORE_SETUP')}

    threading.Thread(target=build, name='biopack-core-setup', daemon=True).start()
