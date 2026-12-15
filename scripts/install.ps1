param([string]$Python = 'python', [string]$Wheelhouse = '')
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$pythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe'
& $Python -c "import sys; assert sys.version_info >= (3,11), 'Python 3.11 or newer is required'"
if ($LASTEXITCODE -ne 0) { throw 'Install Python 3.11+ and rerun this installer.' }
if (-not (Test-Path -LiteralPath $pythonPath)) {
    & $Python -m venv (Join-Path $projectRoot '.venv')
    if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed.' }
}
$pipArgs = @('-m','pip','install')
& $pythonPath -m ensurepip --upgrade
if ($LASTEXITCODE -ne 0) { throw 'pip bootstrap failed.' }
if ($Wheelhouse) { $pipArgs += @('--no-index','--find-links',(Resolve-Path -LiteralPath $Wheelhouse).Path) }
$pipArgs += ($projectRoot + '[web,agent,mcp,test]')
& $pythonPath @pipArgs
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed. Check the pip output; no success was recorded.' }
& $pythonPath -m biopack.cli catalog check
if ($LASTEXITCODE -ne 0) { throw 'Installed catalog check failed.' }
Write-Output 'Installed. Run Start-BioPack.cmd. Docker and a native SIF builder are separate prerequisites; see docs/studio-r10-guide.zh-CN.md.'
