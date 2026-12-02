param([int]$Port = 8800, [string]$PythonPath = '')
$ErrorActionPreference = 'Stop'
$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
if (-not $PythonPath) { $PythonPath = Join-Path $projectRoot '.venv\Scripts\python.exe' }
if (-not (Test-Path -LiteralPath $PythonPath -PathType Leaf)) { throw 'Run Install-BioPack.cmd first, or pass -PythonPath for an installed BioPack environment.' }
$stateRoot = Join-Path $projectRoot '.runtime\research-preparation-dev10'
New-Item -ItemType Directory -Force -Path $stateRoot | Out-Null
$env:BIOPACK_JOB_ROOT = Join-Path $stateRoot 'runtime-jobs'
$connectionPath = Join-Path $stateRoot 'connection.json'
$launchId = [guid]::NewGuid().ToString('N')
$arguments = @('-m','biopack.web.server','--port',"$Port",'--state-dir',('"'+$stateRoot+'"'),'--connection-file',('"'+$connectionPath+'"'))
Start-Process -FilePath $PythonPath -ArgumentList $arguments -WorkingDirectory $projectRoot -WindowStyle Hidden -RedirectStandardOutput (Join-Path $stateRoot ($launchId+'.stdout.log')) -RedirectStandardError (Join-Path $stateRoot ($launchId+'.stderr.log'))
& $PythonPath (Join-Path $projectRoot 'scripts\open-workbench.py') --connection $connectionPath --wait 45
Write-Output "BioPack is opening on port $Port with the persistent research-preparation state. Existing jobs and deliveries are retained."
