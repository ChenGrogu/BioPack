$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $pythonPath)) {
    throw 'Python environment missing. Run Install-BioPack.cmd first.'
}
$logDir = if ($env:BIOPACK_STATE_DIR) { $env:BIOPACK_STATE_DIR } else { Join-Path $HOME '.biopack\console' }
$connectionPath = Join-Path $HOME '.biopack\connection.json'
if (-not $env:BIOPACK_STATE_DIR -and (Test-Path -LiteralPath $connectionPath)) {
    try {
        $previous = Get-Content -LiteralPath $connectionPath -Raw | ConvertFrom-Json
        if ($previous.state_dir -and (Test-Path -LiteralPath $previous.state_dir -PathType Container)) { $logDir = $previous.state_dir }
    } catch { Write-Warning 'Previous connection file could not be read; using the default state folder.' }
}
if (-not $env:BIOPACK_JOB_ROOT) { $env:BIOPACK_JOB_ROOT = Join-Path $logDir 'runtime-jobs' }
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$arguments = @('-m', 'biopack.web.server', '--open', '--state-dir', ('"' + $logDir + '"'))
$launchId = [guid]::NewGuid().ToString('N')
Start-Process -FilePath $pythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logDir ($launchId + '.stdout.log')) -RedirectStandardError (Join-Path $logDir ($launchId + '.stderr.log'))
Write-Output 'BioPack is opening at http://127.0.0.1:8765. Closing this window does not stop queued jobs.'
