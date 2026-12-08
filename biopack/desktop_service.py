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
    }.items():
        os.environ[key] = str(root / name)
    os.environ.pop('BIOPACK_WSL_DISTRO', None)
    os.environ.pop('BIOPACK_ROOT', None)


def publish_connection(root, value):
    temporary = root / 'connection.tmp'
    temporary.write_text(json.dumps(value, indent=2), encoding='utf-8')
    temporary.chmod(0o600)
    temporary.replace(root / 'connection.json')


def serve(root):
    import psutil
    import uvicorn
    from fastapi.responses import JSONResponse
    from biopack.web.app import create_app
    from biopack.process import runtime_session

    root = root.resolve()
    with service_lock(root):
        configure_paths(root)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.bind(('127.0.0.1', 0))
            app = create_app(root / 'state')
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
                if app.state.desktop_writes > 1 or app.state.store.pending():
                    app.state.desktop_stopping = False
                    return JSONResponse({'detail': 'Tasks or requests are active. Finish or cancel them before stopping the service.'}, 409)
                server.should_exit = True
                return {'status': 'stopping'}

            @app.get('/api/desktop/status')
            def status():
                return {**identity, 'pending_jobs': len(app.state.store.pending()),
                        'queue_alive': bool(getattr(app.state.queue, 'thread', None)
                                            and app.state.queue.thread.is_alive())}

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
    args = parser.parse_args()
    try:
        serve(Path(args.data_dir))
    except OSError as exc:
        print(f'Local service could not start: {exc}', file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
