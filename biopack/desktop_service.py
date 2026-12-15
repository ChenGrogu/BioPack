"""Private local service for the desktop package; scientific execution is unchanged."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import sys

from biopack import __version__


@contextmanager
def service_lock(root):
    """Hold an OS lock, not a PID-file heuristic, across startup and serving."""
    root.mkdir(parents=True, exist_ok=True)
    with (root / 'service.lock').open('a+b') as stream:
        stream.seek(0)
        if os.name == 'nt':
            import msvcrt
            if not stream.read(1):
                stream.write(b'0'); stream.flush()
            stream.seek(0)
            msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def configure_paths(root):
    """A new desktop workspace must never adopt an operator's default registries."""
    for key, name in {
        'BIOPACK_ENVIRONMENT_REGISTRY': 'environments.sqlite3',
        'BIOPACK_BUNDLE_REGISTRY': 'bundles.json',
        'BIOPACK_RUNTIME_CONFIG': 'runtime.json',
        'BIOPACK_KNOWLEDGE_DIR': 'knowledge',
        'BIOPACK_JOB_ROOT': 'runtime-jobs',
    }.items():
        os.environ[key] = str(root / name)
    os.environ.pop('BIOPACK_WSL_DISTRO', None)
    os.environ.pop('BIOPACK_ROOT', None)


def publish_connection(root, value):
    temporary = root / 'connection.tmp'
    temporary.write_text(json.dumps(value, indent=2), encoding='utf-8')
    temporary.chmod(0o600)
    temporary.replace(root / 'connection.json')


def service_status(identity, queue):
    """Return liveness without disk or runtime calls on the reconnect path.

    The last observed pending count is explicitly dated and is never used to
    authorize shutdown. The stop endpoint still reads the durable job store.
    """
    health = queue.health()
    return {**identity, 'pending_jobs': health['pending_snapshot']['count'],
            'pending_jobs_observation': health['pending_snapshot'],
            'queue_alive': bool(getattr(queue, 'thread', None) and queue.thread.is_alive()),
            'queue_health': health}


def auxiliary_pending(store):
    """Protect durable conversion and model requests from an idle-only shutdown."""
    with store.connect() as db:
        tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for name in ('conversion_jobs','method_usage_answers','consultation_turns'):
            if name in tables and db.execute(f"SELECT 1 FROM {name} WHERE status IN ('queued','running') LIMIT 1").fetchone():
                return True
    return False


def serve(root, *, enable_targets=True, prepare_core=False, sif_only=False):
    import psutil
    import uvicorn
    from fastapi.responses import JSONResponse
    from biopack.web.app import create_app
    from biopack.process import runtime_session

    root = root.resolve()
    with service_lock(root):
        configure_paths(root)
        os.environ.pop('BIOPACK_CODEX_RELAY_ROOT', None)
        if prepare_core and not enable_targets:
            os.environ['BIOPACK_CODEX_RELAY_ROOT'] = str(root)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(('127.0.0.1', 0))
            app = create_app(root / 'state', enable_targets=enable_targets, workspace_root=root)
            if prepare_core and not enable_targets:
                from biopack.web.codex_relay import install
                install(app)
            app.state.sif_only=sif_only
            if prepare_core and not sif_only:
                from biopack.web.core_setup import prepare
                prepare(app, root)

                @app.post('/api/health/prepare-core')
                async def retry_core():
                    if app.state.core_setup['status'] == 'failed':
                        prepare(app, root)
                    return app.state.core_setup
            server = uvicorn.Server(uvicorn.Config(app, log_level='warning', access_log=False))
            identity = {'kind': 'biopack-desktop-service', 'version': __version__,
                        'data_dir': str(root), 'pid': os.getpid(),
                        'created': psutil.Process().create_time()}

            app.state.desktop_writes = 0
            app.state.desktop_stopping = False

            @app.middleware('http')
            async def admission(request, call_next):
                write = request.method not in ('GET', 'HEAD', 'OPTIONS')
                if write and app.state.desktop_stopping:
                    return JSONResponse({'detail': 'Service is stopping.'}, 503)
                if write:
                    app.state.desktop_writes += 1
                try:
                    return await call_next(request)
                finally:
                    if write:
                        app.state.desktop_writes -= 1

            @app.post('/api/desktop/stop')
            def stop():
                app.state.desktop_stopping = True
                if (app.state.desktop_writes > 1 or app.state.store.pending() or auxiliary_pending(app.state.store)
                        or app.state.market.busy()
                        or getattr(app.state, 'core_setup', {}).get('status') == 'building'):
                    app.state.desktop_stopping = False
                    return JSONResponse({'detail': 'Tasks or requests are active. Finish or cancel them before stopping the service.'}, 409)
                server.should_exit = True
                return {'status': 'stopping'}

            @app.get('/api/desktop/status')
            async def status():
                return service_status(identity, app.state.queue)

            # create_app ends with a catch-all StaticFiles mount. Desktop-only
            # endpoints must precede that mount, just like the existing REST API.
            from starlette.routing import Mount
            app.router.routes.sort(key=lambda route: isinstance(route, Mount))

            token = (root / 'state' / 'token').read_text().strip()
            publish_connection(root, {**identity, 'url': f'http://127.0.0.1:{sock.getsockname()[1]}',
                                      'token': token, 'state_dir': str(root / 'state')})
            print(f'BioPack desktop service {__version__}', flush=True)
            with runtime_session():
                server.run(sockets=[sock])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--data-dir', required=True)
    parser.add_argument('--workspace-only', action='store_true')
    parser.add_argument('--sif-only', action='store_true')
    parser.add_argument('--prepare-core', action='store_true')
    args = parser.parse_args()
    try:
        serve(Path(args.data_dir), enable_targets=not args.workspace_only, prepare_core=args.prepare_core, sif_only=args.sif_only)
    except OSError as exc:
        print(f'Local service could not start: {exc}', file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
