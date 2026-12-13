"""One local, password-only OpenSSH prompt. Also runs as an isolated script."""
from contextlib import contextmanager
from multiprocessing.connection import Client
import os
from pathlib import Path
import secrets
import socket
import sys
import tempfile
import threading
import time


def _answer():
    """The helper has no arguments or files containing the SSH password."""
    with Client(os.environ['BIOPACK_ASKPASS_PIPE']) as pipe:
        pipe.send_bytes(bytes.fromhex(os.environ['BIOPACK_ASKPASS_CHALLENGE']))
        if not pipe.poll(5):
            return 1
        data = pipe.recv_bytes(1023)
        pipe.send_bytes(b'')
    sys.stdout.buffer.write(data + b'\n')
    return 0


if __name__ == '__main__':
    try:
        sys.exit(_answer())
    except (KeyError, ValueError, EOFError, OSError):
        sys.exit(1)


def _accept(address, stop, ready):
    # multiprocessing.Listener.accept() cannot be cancelled when e.g. host
    # verification fails before OpenSSH starts the helper. Use a bounded wait.
    deadline = time.monotonic() + 25
    if os.name == 'nt':
        import _winapi
        from multiprocessing.connection import PipeConnection
        flags = (_winapi.PIPE_ACCESS_DUPLEX | _winapi.FILE_FLAG_OVERLAPPED |
                 _winapi.FILE_FLAG_FIRST_PIPE_INSTANCE)
        mode = _winapi.PIPE_TYPE_MESSAGE | _winapi.PIPE_READMODE_MESSAGE | 0x8  # PIPE_REJECT_REMOTE_CLIENTS
        handle = _winapi.CreateNamedPipe(address, flags, mode, 1, 4096, 4096, 0, _winapi.NULL)
        pipe = PipeConnection(handle)
        try:
            event = _winapi.ConnectNamedPipe(handle, overlapped=True)
            ready.set()
            while not stop.is_set() and time.monotonic() < deadline:
                if _winapi.WaitForSingleObject(event.event, 100) == _winapi.WAIT_OBJECT_0:
                    _, error = event.GetOverlappedResult(True)
                    if not error:
                        return pipe
                    break
            else:
                event.cancel()
                event.GetOverlappedResult(True)
        except BaseException:
            pipe.close()
            raise
        pipe.close()
    else:
        from multiprocessing.connection import Connection
        with socket.socket(socket.AF_UNIX) as listener:
            listener.bind(address)
            listener.listen(1)
            listener.settimeout(.1)
            ready.set()
            while not stop.is_set() and time.monotonic() < deadline:
                try:
                    client, _ = listener.accept()
                except TimeoutError:
                    continue
                return Connection(client.detach())
    return None


def _serve(address, challenge, password, stop, ready):
    try:
        pipe = _accept(address, stop, ready)
        if pipe is None:
            return
        with pipe:
            if (pipe.poll(3) and secrets.compare_digest(pipe.recv_bytes(32), challenge)
                    and not stop.is_set()):
                pipe.send_bytes(password.encode('utf-8'))
                # Wait for the helper to receive the message before closing.
                if pipe.poll(3):
                    pipe.recv_bytes(0)
    except (OSError, EOFError, ValueError):
        # No fallback, no retry, and no credential-bearing diagnostics.
        return


@contextmanager
def askpass(env, password):
    if not password:
        yield env
        return
    # A new, short-lived IPC endpoint for each of setup and forwarding. Only
    # the helper proving knowledge of this random one-use capability gets a reply.
    with tempfile.TemporaryDirectory(prefix='bp-ssh-') as tmp:
        windows = os.name == 'nt'
        helper = Path(tmp) / ('prompt.cmd' if windows else 'prompt')
        command = ('@echo off\r\nsetlocal DisableDelayedExpansion\r\n'
                   '"%BIOPACK_ASKPASS_PYTHON%" -I -S -B "%BIOPACK_ASKPASS_SCRIPT%"\r\n' if windows else
                   '#!/bin/sh\nexec "$BIOPACK_ASKPASS_PYTHON" -I -S -B "$BIOPACK_ASKPASS_SCRIPT"\n')
        helper.write_bytes(command.encode('ascii'))
        helper.chmod(0o700)
        address = ('\\\\.\\pipe\\biopack-' + secrets.token_hex(20) if windows else str(Path(tmp) / 'ask'))
        challenge = secrets.token_bytes(32)
        stop = threading.Event()
        ready = threading.Event()
        worker = threading.Thread(target=_serve, args=(address, challenge, password, stop, ready), daemon=True)
        worker.start()
        try:
            if not ready.wait(4):
                raise OSError('Local OpenSSH password helper did not start')
            yield dict(env, SSH_ASKPASS=str(helper), SSH_ASKPASS_REQUIRE='force', DISPLAY='biopack:0',
                       BIOPACK_ASKPASS_PYTHON=sys.executable, BIOPACK_ASKPASS_SCRIPT=str(Path(__file__).resolve()),
                       BIOPACK_ASKPASS_PIPE=address, BIOPACK_ASKPASS_CHALLENGE=challenge.hex())
        finally:
            stop.set()
            worker.join(4)
