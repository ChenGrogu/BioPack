"""Explicit user-invoked connector installation; no model credentials are read."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

codex = shutil.which('codex')
bridge = Path(sys.executable).parent / ('biopack-mcp.exe' if os.name == 'nt' else 'biopack-mcp')
if not codex or not bridge.is_file():
    sys.exit('Install/authenticate Codex and install BioPack with [web,agent,mcp] extras first.')
subprocess.run([codex, 'mcp', 'add', 'biopack', '--', str(bridge)], check=True)
print('BioPack MCP configured. Start the local console, then reopen your Codex chat to load its tools.')
