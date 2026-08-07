$ProjectRoot = Split-Path -Parent $PSScriptRoot
$RuntimeDir = Join-Path $ProjectRoot "logs\demo-runtime"

foreach ($Name in @("recognition", "frontend", "backend")) {
    $PidFile = Join-Path $RuntimeDir "$Name.pid"
    if (-not (Test-Path -LiteralPath $PidFile)) {
        continue
    }
    $ProcessId = Get-Content -LiteralPath $PidFile | Select-Object -First 1
    $Process = Get-Process -Id $ProcessId -ErrorAction SilentlyContinue
    if ($Process) {
        Stop-Process -Id $ProcessId
        Write-Host "Stopped $Name (PID $ProcessId)"
    }
    Remove-Item -LiteralPath $PidFile -ErrorAction SilentlyContinue
}
