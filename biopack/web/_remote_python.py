"""Fixed, user-scoped Python bootstrap for SSH servers without a suitable interpreter."""
import hashlib
from pathlib import Path
import shlex
import urllib.request

# Digest and length from the immutable upstream release. Never accept a URL,
# script, path or checksum supplied by an SSH peer.
ARCHIVE = 'cpython-3.11.18+20261211-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz'
SIZE = 28_533_694
SHA256 = 'b1b490d2bd4345cf064f50dbaca19ada9a98b226beb8f3c2a17d39196c1e080a'
URL = ('https://github.com/astral-sh/python-build-standalone/releases/download/20261211/'
       + ARCHIVE.replace('+', '%2B'))


def read_archive(directory: Path) -> bytes:
    """Prefer the offline copy shipped alongside the deployment wheel."""
    path = directory / ARCHIVE
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError('Unexpected portable archive path')
    if path.is_file():
        with path.open('rb') as stream:
            data = stream.read(SIZE + 1)
    else:
        with urllib.request.urlopen(URL, timeout=90) as stream:
            if not stream.geturl().startswith('https://'):
                raise ValueError('Insecure redirect')
            data = stream.read(SIZE + 1)
    if len(data) != SIZE or hashlib.sha256(data).hexdigest() != SHA256:
        raise ValueError('Portable Python integrity check failed')
    return data


RUN_SETUP = ('import sys; exec(compile(sys.stdin.buffer.read(int(sys.stdin.buffer.readline())), '
             '"biopack-setup", "exec"))')

# These are constant commands. No user input is interpolated into shell text.
# Probes must never consume a single byte of the binary setup stream.
_COMMON = r"""
fail() { printf 'BIOPACK_RESULT {"error":"%s"}\n' "$1"; exit 0; }
[ "$(uname -s)" = Linux ] || fail platform
usable() {
    "$1" -I -c 'import sys, venv, ensurepip, ssl, sqlite3
if sys.version_info < (3, 11): raise SystemExit(1)
ensurepip.version()' </dev/null >/dev/null 2>&1
}
cache="$HOME/.biopack-python"
base="$cache/cpython-3.11.18-20261211-x86_64"
py="$base/bin/python3.11"
"""
_REQUIREMENTS = r"""
[ "$(uname -m)" = x86_64 ] || fail python_unsupported
case "$HOME" in /*) ;; *) fail python_storage ;; esac
for tool in sha256sum tar gzip mkdir mktemp mv head tail cat rm stat id; do
    command -v "$tool" >/dev/null || fail python_tools
done
private() {
    [ -d "$1" ] && [ ! -L "$1" ] && [ "$(stat -c %u "$1")" = "$(id -u)" ] || return 1
    case "$(stat -c %a "$1")" in 700|2700) return 0;; *) return 1;; esac
}
if [ -e "$cache" ] || [ -L "$cache" ]; then
    private "$cache" || fail python_storage
fi
"""
_FIND = r"""
for p in python3.11 python3.12 python3.13 python3 python \
    "$HOME/.local/bin/python3" "$HOME/miniconda3/bin/python" \
    "$HOME/anaconda3/bin/python" "$HOME/miniforge3/bin/python" \
    /opt/conda/bin/python /usr/local/bin/python3 /usr/bin/python3; do
    if command -v "$p" >/dev/null 2>&1 && usable "$p"; then
        exec "$p" -I -u -c @RUN@
    fi
done
"""
_REUSE = r"""
if [ -e "$base" ] || [ -L "$base" ]; then
    [ -d "$base" ] && [ ! -L "$base" ] && usable "$py" || fail python_runtime
    exec "$py" -I -u -c @RUN@
fi
cat >/dev/null
fail need_python
"""
# Keep the archive and the setup payload in one SSH transfer. Split a regular
# file, not a pipe, so a utility reading ahead cannot consume the next frame.
_INSTALL = r"""
umask 077
mkdir -m 700 "$cache" 2>/dev/null || private "$cache" || fail python_storage
cd "$cache" || fail python_storage
stage=$(mktemp -d ./stage.XXXXXXXXXX) || fail python_storage
trap 'rm -rf -- "$stage"' EXIT
cat > "$stage/input" || fail python_storage
head -c @SIZE@ "$stage/input" > "$stage/python.tar.gz" || fail python_storage
printf '%s  %s\n' '@SHA@' "$stage/python.tar.gz" | sha256sum -c - >/dev/null || fail python_integrity
tar --no-same-owner -xzf "$stage/python.tar.gz" -C "$stage" || fail python_storage
usable "$stage/python/bin/python3.11" || fail python_runtime
# Publish once. Another connection may have completed the same installation.
if [ ! -e "$base" ] && [ ! -L "$base" ]; then
    mv -T "$stage/python" "$base" 2>/dev/null || [ -d "$base" ] || fail python_storage
fi
[ -d "$base" ] && [ ! -L "$base" ] && usable "$py" || fail python_runtime
tail -c +@START@ "$stage/input" | "$py" -I -u -c @RUN@
"""


def _command(script):
    script = script.replace('@RUN@', shlex.quote(RUN_SETUP)).replace('@SIZE@', str(SIZE))
    script = script.replace('@START@', str(SIZE + 1)).replace('@SHA@', SHA256)
    return 'sh -c ' + shlex.quote(script)


BOOT = _command(_COMMON + _FIND + _REQUIREMENTS + _REUSE)
# The bundled Linux wheels have a CPython 3.11 ABI. Use the pinned private
# interpreter even if the SSH account's default is a newer Python.
BOOT_OFFLINE = _command(_COMMON + _REQUIREMENTS + _REUSE)
BOOT_PORTABLE = _command(_COMMON + _REQUIREMENTS + _INSTALL)
