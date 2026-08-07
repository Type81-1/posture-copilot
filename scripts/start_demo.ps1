param(
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$ProjectRoot = Split-Path -Parent $PSScriptRoot
$RuntimeDir = Join-Path $ProjectRoot "logs\demo-runtime"
$ProcessPath = $env:Path
[Environment]::SetEnvironmentVariable("PATH", $null, "Process")
[Environment]::SetEnvironmentVariable("Path", $ProcessPath, "Process")
$PythonExe = (Get-Command python -ErrorAction Stop).Source
$NpmExe = (Get-Command npm.cmd -ErrorAction Stop).Source
New-Item -ItemType Directory -Force -Path $RuntimeDir | Out-Null

function Start-DemoProcess {
    param(
        [string]$Name,
        [string]$FilePath,
        [string[]]$ArgumentList,
        [string]$WorkingDirectory
    )
    $OutputLog = Join-Path $RuntimeDir "$Name.out.log"
    $ErrorLog = Join-Path $RuntimeDir "$Name.err.log"
    $Process = Start-Process `
        -FilePath $FilePath `
        -ArgumentList $ArgumentList `
        -WorkingDirectory $WorkingDirectory `
        -WindowStyle Hidden `
        -RedirectStandardOutput $OutputLog `
        -RedirectStandardError $ErrorLog `
        -PassThru
    Set-Content -LiteralPath (Join-Path $RuntimeDir "$Name.pid") -Value $Process.Id
    return $Process
}

$Backend = Start-DemoProcess `
    -Name "backend" `
    -FilePath $PythonExe `
    -ArgumentList @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000") `
    -WorkingDirectory (Join-Path $ProjectRoot "server")

$Frontend = Start-DemoProcess `
    -Name "frontend" `
    -FilePath $NpmExe `
    -ArgumentList @("run", "dev", "--", "--host", "127.0.0.1", "--port", "5173") `
    -WorkingDirectory (Join-Path $ProjectRoot "client")

Start-Sleep -Seconds 3

$Simulation = Start-DemoProcess `
    -Name "recognition" `
    -FilePath $PythonExe `
    -ArgumentList @("extension/posture_guardian/recognition_monitor.py", "--simulate", "--loop", "--interval", "0.5") `
    -WorkingDirectory $ProjectRoot

Start-Sleep -Seconds 2
foreach ($Entry in @(
    @{ Name = "backend"; Process = $Backend },
    @{ Name = "frontend"; Process = $Frontend },
    @{ Name = "recognition"; Process = $Simulation }
)) {
    if ($Entry.Process.HasExited) {
        $ErrorLog = Join-Path $RuntimeDir "$($Entry.Name).err.log"
        $Details = Get-Content -LiteralPath $ErrorLog -Raw -ErrorAction SilentlyContinue
        throw "$($Entry.Name) failed to start. $Details"
    }
}

Write-Host "Backend PID: $($Backend.Id)"
Write-Host "Frontend PID: $($Frontend.Id)"
Write-Host "Recognition PID: $($Simulation.Id)"
Write-Host "Open: http://127.0.0.1:5173/copilot"

if (-not $NoBrowser) {
    Start-Process "http://127.0.0.1:5173/copilot"
}
