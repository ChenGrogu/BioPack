"""Build plans for Docker and native SIF. Only controller-owned instructions become shell."""

import json
import os
import re
import shlex
import shutil
import zipfile

from biopack import process as transport
from biopack.common import ROOT, read_json, require, sha256


def output_format(config):
    value = config.get('image_format', 'both')
    require(value in ('both', 'docker', 'sif'), 'E_PARAMETER', 'image_format must be both, docker or sif')
    return value


def native_runtime():
    for name in ('apptainer', 'singularity'):
        if transport.runtime_available(name):
            return name
    require(
        False,
        'E_RUNTIME_HOST',
        '仅 SIF 需要在运行位置安装 Apptainer 或 SingularityCE，并允许无特权构建。不会改用 Docker。',
    )


def exec_sif(runtime, image, argv):
    return [
        runtime,
        'exec',
        '--containall',
        '--cleanenv',
        '--no-home',
        '--no-eval',
        '--net',
        '--network',
        'none',
        '--pwd',
        '/work',
        str(image),
        *argv,
    ]


def definition(context, base, lines, native=False):
    """Render the small, fixed build vocabulary emitted by the two context generators."""
    require(
        re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._/:-]*(?:@sha256:[0-9a-f]{64})?', base),
        'E_PARAMETER',
        'Expected a registry image reference',
    )
    location = '/opt/native' if native else '/opt/biopack'
    setup = [
        'set -eu',
        'mkdir -p /work /cache /outputs ' + location,
        'chmod 1777 /work /cache /outputs',
        'cd ' + location,
    ]
    env = []
    if native:
        setup += [
            'cp -a /opt/biopack-build/sources /opt/sources',
            'cp /opt/biopack-build/environment.json /opt/biopack-build/native_entry.py .',
        ]
    else:
        shutil.copyfile(ROOT / 'requirements.lock', context / 'requirements.lock')
        setup += [
            'cp -a /opt/biopack-build/. .',
            'python -m pip install --no-cache-dir -r requirements.lock',
            "sed -i 's|http://|https://|g' /etc/apt/sources.list.d/debian.sources",
            'apt-get update',
            'apt-get install -y --no-install-recommends r-base-core r-bioc-edger=4.4.2+dfsg-1',
            "printf '%s\\n' '#!/usr/bin/env python' 'from biopack.cli import biotool' 'raise SystemExit(biotool())' > /usr/local/bin/biotool",
            'chmod 755 /usr/local/bin/biotool',
        ]
        env += ['export HOME=/work XDG_CACHE_HOME=/cache NUMBA_CACHE_DIR=/cache/numba PYTHONUNBUFFERED=1']
    entry = None
    for line in lines:
        op, _, arg = line.partition(' ')
        if op in ('FROM', 'USER', 'COPY'):
            continue
        if op == 'WORKDIR':
            setup.append('cd ' + shlex.quote(arg))
        elif op == 'ENV':
            for pair in arg.split():
                require(
                    re.fullmatch(r'[A-Za-z_][A-Za-z0-9_]*=[A-Za-z0-9_./:-]+(?::\$PATH)?', pair),
                    'E_ADAPTER',
                    'Invalid build environment assignment',
                )
                setup.append('export ' + pair)
                env.append('export ' + pair)
        elif op == 'RUN' and arg.startswith('['):
            # Preserve argv literally, including multiline Python, never render model text as shell.
            argv = json.loads(arg)
            encoded = json.dumps(argv, ensure_ascii=True).replace('{', r'\u007b').replace('}', r'\u007d')
            setup.append(
                "python -c 'import json,os,sys; a=json.loads(sys.argv[1]); os.execvp(a[0],a)' "
                + shlex.quote(encoded)
            )
        elif op == 'RUN' and (
            arg.startswith('python -m pip freeze --all > /opt/')
            or arg == 'mkdir -p /work /outputs && chmod 1777 /work /outputs'
        ):
            setup.append(arg)
        elif op == 'RUN' and arg.startswith(
            'apt-get update && apt-get install -y --no-install-recommends '
        ):
            require(
                re.fullmatch(
                    r'apt-get update && apt-get install -y --no-install-recommends [a-zA-Z0-9.+:~=_ -]+ && rm -rf /var/lib/apt/lists/\*',
                    arg,
                ),
                'E_NATIVE_PLAN',
                'Invalid system package list',
            )
            setup.append(arg)
        elif op == 'ENTRYPOINT':
            entry = shlex.join(json.loads(arg))
        else:
            require(False, 'E_ADAPTER', 'Unsupported build instruction: ' + op)
    require(entry, 'E_ADAPTER', 'Missing image entrypoint')
    body = [
        'Bootstrap: docker',
        f'From: {base}',
        '',
        '%files',
        '    context /opt/biopack-build',
        '',
        '%post',
        *('    ' + s for s in setup),
        '    rm -rf /opt/biopack-build',
        '',
        '%environment',
        *('    ' + s for s in env),
        '',
        '%runscript',
        '    exec ' + entry + ' "$@"',
        '',
    ]
    (context.parent / 'Apptainer.def').write_bytes('\n'.join(body).encode())


def build_sif(runtime, attempt, timeout):
    from .controller import process

    image = attempt / 'image.sif'
    require(not image.exists(), 'E_OUTPUT_EXISTS', 'SIF output already exists')
    result = process(
        [runtime, 'build', '--fakeroot', 'image.sif', 'Apptainer.def'],
        attempt / 'build.log',
        timeout,
        cwd=attempt,
    )
    if result['returncode'] == 0:
        require(
            image.is_file() and not image.is_symlink() and image.stat().st_size > 0,
            'E_BUILD',
            'Builder returned without producing a SIF file',
        )
        check = process([runtime, 'inspect', str(image)], attempt / 'inspect.log', 90)
        require(check['returncode'] == 0, 'E_BUILD', 'Cannot inspect built SIF')
    return result


def publish_sif(runtime, attempt, root, digest):
    image = root / 'image.sif'
    built = attempt / 'image.sif'
    require(sha256(built) == digest, 'E_CHECKSUM', 'SIF changed after build')
    if built != image:
        if image.exists():
            require(sha256(image) == digest, 'E_CHECKSUM', 'Existing SIF differs from new build')
        else:
            try:
                os.link(built, image)
            except OSError:
                shutil.copyfile(built, image)
            require(sha256(image) == digest, 'E_CHECKSUM', 'SIF copy differs from build')
    return {
        'docker_archive': {'status': 'not_run'},
        'sif': {
            'status': 'passed',
            'path': image.name,
            'sha256': digest,
            'size_bytes': image.stat().st_size,
            'builder': runtime,
            'source': 'Apptainer.def',
        },
    }


def verify_context(context):
    manifest = context / 'context-manifest.json'
    require(manifest.is_file() and not manifest.is_symlink(), 'E_FROZEN', 'Missing context manifest')
    data = read_json(manifest)
    expected = (
        {row['path']: row['sha256'] for row in data['files']}
        if isinstance(data.get('files'), list)
        else data
    )
    actual = {}
    for path in context.rglob('*'):
        require(
            not path.is_symlink() and path.resolve().is_relative_to(context.resolve()),
            'E_FROZEN',
            'Unsafe build context entry',
        )
        if path.is_file() and path != manifest:
            actual[path.relative_to(context).as_posix()] = sha256(path)
    require(actual == expected, 'E_FROZEN', 'Build context changed after generation')


def recipes(context, root, mode, parent=None, parent_id=None):
    """Copy final instructions and only the frozen context. No job folder, logs or controller state."""
    verify_context(context)
    names = []
    if mode != 'sif':
        shutil.copyfile(context / 'Dockerfile', root / 'Dockerfile')
        names.append('Dockerfile')
    if mode == 'both':
        (root / 'Apptainer.def').write_bytes(b'Bootstrap: docker-archive\nFrom: image.docker.tar\n')
    elif mode == 'sif' and context.parent != root:
        shutil.copyfile(context.parent / 'Apptainer.def', root / 'Apptainer.def')
    if mode != 'docker':
        names.append('Apptainer.def')
    notes = []
    if mode != 'sif':
        base = (root / 'Dockerfile').read_text(encoding='utf8').splitlines()[0].split()[1]
        notes += [
            'Use the original base image on the build host. If supplied, load it first with docker load -i linux-core.tar.',
            'Original reference: ' + str(parent),
            'Check the image ID before tagging the base:',
            'docker image inspect ' + str(parent_id),
            'docker tag ' + str(parent_id) + ' ' + base,
            'docker build -t biopack-rebuilt -f Dockerfile context',
        ]
    if mode == 'both':
        notes.append('Place the delivered image.docker.tar beside Apptainer.def before building the SIF.')
    if mode != 'docker':
        notes += [
            'apptainer build --fakeroot image.sif Apptainer.def',
            'Or use singularity in place of apptainer.',
        ]
    with zipfile.ZipFile(root / 'build-context.zip', 'w', zipfile.ZIP_DEFLATED) as out:
        for name in names:
            out.write(root / name, name)
        out.writestr('BUILD.txt', '\n'.join(notes) + '\n')
        for p in sorted(context.rglob('*')):
            if p.is_file() and p != context / 'Dockerfile':
                out.write(p, 'context/' + p.relative_to(context).as_posix())
    names.append('build-context.zip')
    return {
        n: {
            'status': 'passed',
            'path': n,
            'sha256': sha256(root / n),
            'size_bytes': (root / n).stat().st_size,
        }
        for n in names
    }


def inventory(runtime, image, folder):
    from .controller import process
    from .environments import inventory_code

    path = folder / 'sif-inventory.json'
    result = process(exec_sif(runtime, image, ['python', '-c', inventory_code()]), path, 90)
    if result['returncode']:
        return {'status': 'failed', 'runtime': runtime}
    data = read_json(path)
    data.update(status='passed', runtime=runtime, image_id='sif:' + sha256(image))
    return data


def delivered(receipt, mode):
    return all(
        receipt[k].get('status') == 'passed'
        for k in {'sif': ('sif',), 'docker': ('docker_archive',), 'both': ('docker_archive', 'sif')}[mode]
    )
