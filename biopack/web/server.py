import argparse
import json
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path
from biopack.common import write_json
from biopack import __version__


def serve(argv=None):
    parser = argparse.ArgumentParser(prog='biopack web')
    parser.add_argument('--port', type=int, default=8765)
    parser.add_argument('--state-dir')
    parser.add_argument('--config', help='Trusted agent configuration, kept on the host')
    parser.add_argument('--connection-file')
    parser.add_argument('--open', action='store_true')
    args = parser.parse_args(argv)
    if not 1024 <= args.port <= 65535:
        parser.error('Use a local unprivileged port between 1024 and 65535')
    try:
        import uvicorn
        from biopack.web.app import create_app, DEFAULT_STATE, DEFAULT_CONNECTION
    except ImportError as exc:
        parser.error('Install console dependencies: python -m pip install -e ".[web,agent]". ' + str(exc))
    connection = Path(args.connection_file) if args.connection_file else DEFAULT_CONNECTION
    url = f'http://127.0.0.1:{args.port}'
    if connection.exists():
        previous = json.loads(connection.read_text(encoding='utf-8'))
        if previous.get('url') == url:
            try:
                request = urllib.request.Request(url + '/api/health', headers={'Authorization': 'Bearer ' + previous['token']})
                with urllib.request.urlopen(request, timeout=6) as response:
                    if response.status == 200:
                        if args.open:
                            webbrowser.open(url + '/#token=' + previous['token'])
                        print('Existing BioPack console: ' + url)
                        return 0
            except (OSError, KeyError):
                pass
    # Bind before writing the connection file, so a port conflict cannot corrupt it.
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        sock.bind(('127.0.0.1', args.port))
    except OSError:
        sock.close()
        parser.error(f'Port {args.port} is occupied. Select another port with --port.')
    app = create_app(args.state_dir or DEFAULT_STATE, config_file=args.config)
    token = (app.state.store.root / 'token').read_text().strip()
    write_json(connection, {'url': url, 'token': token, 'state_dir': str(app.state.store.root), 'python': sys.executable, 'version': __version__})
    connection.chmod(0o600)
    print('BioPack local console: ' + url, flush=True)
    print('Connection file (contains a private token): ' + str(connection), flush=True)
    server = uvicorn.Server(uvicorn.Config(app, host='127.0.0.1', port=args.port, log_level='warning', access_log=False, lifespan='on'))
    if args.open:
        def open_when_ready():
            deadline = time.monotonic() + 90
            while not server.started and time.monotonic() < deadline and not server.should_exit:
                time.sleep(.1)
            if server.started:
                webbrowser.open(url + '/#token=' + token)
        threading.Thread(target=open_when_ready, daemon=True).start()
    try:
        from biopack.process import runtime_session
        with runtime_session():server.run(sockets=[sock])
    finally:
        sock.close()
    return 0


if __name__ == '__main__':
    sys.exit(serve())
