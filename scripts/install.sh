#!/usr/bin/env bash
set -euo pipefail
project_root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
python_bin="${BIOPACK_PYTHON:-python3}"
"$python_bin" -c 'import sys; assert sys.version_info >= (3,11), "Python 3.11+ required"'
if [[ ! -x "$project_root/.venv/bin/python" ]]; then "$python_bin" -m venv "$project_root/.venv"; fi
"$project_root/.venv/bin/python" -m ensurepip --upgrade
"$project_root/.venv/bin/python" -m pip install "$project_root[web,agent,mcp,test]"
"$project_root/.venv/bin/biopack" catalog check
printf '%s\n' 'Installed. Start with: bash scripts/start-console.sh'
