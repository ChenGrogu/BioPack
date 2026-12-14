"""Locate the installed desktop engine without opening the GUI or reading auth."""
import os
from pathlib import Path
import re
import subprocess
import sys

from biopack.common import require


def installation():
    if sys.platform == 'win32':
        shell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        try:
            result = subprocess.run(
                [str(shell), '-NoProfile', '-NonInteractive', '-Command',
                 "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
                 "Get-AppxPackage -Name OpenAI.Codex | "
                 "Where-Object PackageFamilyName -eq 'OpenAI.Codex_2p2nqsd0c76g0' | "
                 "Select-Object -First 1 -ExpandProperty InstallLocation"],
                timeout=12, check=True, capture_output=True, encoding='utf-8-sig',
                creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            root = Path(result.stdout.strip())
            if root.is_absolute() and (root / 'app/Codex.exe').is_file():
                return root / 'app/resources/codex.exe'
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    if sys.platform == 'darwin':
        for root in (Path('/Applications'), Path.home() / 'Applications'):
            app = root / 'Codex.app/Contents'
            if (app / 'MacOS/Codex').is_file():
                return app / 'Resources/codex'
    return None


def probe():
    path = installation()
    ready = bool(path and path.is_file() and os.access(path, os.X_OK))
    message = ('已找到 Codex 桌面客户端及内置引擎。未检查登录或调用模型。' if ready else
               '检测到 Codex 桌面客户端，但内置引擎不可用。请更新客户端。' if path else
               '未找到 Codex 桌面客户端。请在本机安装并用当前用户登录。')
    return dict(installed=bool(path), available=ready, status='not_run' if ready else 'failed',
                code='DESKTOP_NOT_PROBED' if ready else 'E_CODEX_DESKTOP', message=message)


def validate_model(name):
    require(isinstance(name, str) and (not name or re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9._-]{0,159}', name)),
            'E_MODEL_CONFIG', '请使用模型名称或留空使用桌面客户端默认模型。')
