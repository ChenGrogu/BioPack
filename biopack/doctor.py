"""Read-only installation diagnostics; availability is not scientific validation."""
from concurrent.futures import ThreadPoolExecutor
import importlib.metadata
import platform
import shutil
import sys
import time
from biopack import __version__, process
from biopack.packaging.codex_desktop import probe as desktop_probe


def _probe(name, args):
    started = time.monotonic()
    try:
        result = process.run(args, capture_output=True, text=True, timeout=30)
        return name, {'status':'passed' if result.returncode == 0 else 'blocked',
                      'version':result.stdout.strip()[:1000], 'returncode':result.returncode,
                      'elapsed_seconds':round(time.monotonic()-started,3)}
    except (OSError, process.TimeoutExpired, ValueError) as exc:
        return name, {'status':'blocked','reason':type(exc).__name__,
                      'action':'Check the installed runtime and selected backend; start Docker if required.'}


def diagnose():
    from biopack.integrity import check
    try:
        definitions = check()
    except Exception as exc:
        definitions = {'status':'failed','reason':str(exc)}
    checks = {}
    commands = [('docker',['docker','version','--format','{{.Server.Version}}']),
                ('singularity',['singularity','--version']),('apptainer',['apptainer','--version'])]
    with ThreadPoolExecutor(max_workers=3) as pool:
        checks.update(pool.map(lambda item:_probe(*item), commands))
    dependencies = {}
    for name in ('fastapi','uvicorn','pypdf','mcp','anndata'):
        try: dependencies[name] = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError: dependencies[name] = None
    ready = checks['docker']['status']=='passed' and any(checks[k]['status']=='passed' for k in ('singularity','apptainer'))
    return {'status':'passed' if ready and definitions.get('status')=='passed' else 'partial',
            'biopack':__version__,'python':sys.version.split()[0], 'platform':platform.platform(),
            'backend':{'type':'wsl' if process.wsl_distribution() else 'native','distribution':process.wsl_distribution()},
            'definitions':definitions,'runtimes':checks,'dependencies':dependencies,
            'model':{'codex_desktop':desktop_probe(),'codex_command_available':bool(shutil.which('codex')),'authentication':'not_tested',
                     'alternative':'Configure an OpenAI-compatible API in the web console.'},
            'scope':'Availability check only. Image builds, analyses, offline operation and method fidelity require separate tests.'}
