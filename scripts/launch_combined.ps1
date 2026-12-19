# Start the combined Linux API and Windows React gateway on loopback.
param([string]$LinuxPython='/tmp/physimesh-web-venv/bin/python', [string]$Distribution='Ubuntu')
$ErrorActionPreference='Stop'
$root=(Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$state=Join-Path $root '.runtime'
New-Item -ItemType Directory -Path $state -Force | Out-Null
$linuxRoot=((& wsl.exe -d $Distribution -- wslpath -a ($root.Replace('\','/'))) -join '').Trim()
if ($LASTEXITCODE -ne 0 -or -not $linuxRoot.StartsWith('/')) { throw 'Could not resolve the WSL source path' }
$env:PHYSIMESH_API_TOKEN=[Convert]::ToHexString([Security.Cryptography.RandomNumberGenerator]::GetBytes(32)).ToLowerInvariant()
$env:PHYSIMESH_API_PORT='8721'
$env:PHYSIMESH_UI_PORT='8712'
$env:PHYSIMESH_WEB_PORT='5174'
$env:PHYSIMESH_PYTHON=$LinuxPython
$exports='PHYSIMESH_API_TOKEN:PHYSIMESH_API_PORT:PHYSIMESH_UI_PORT:PHYSIMESH_PYTHON:PHYSIMESH_JOB_STORAGE_BYTES'
$env:WSLENV=(@($env:WSLENV,$exports) | Where-Object {$_}) -join ':'
# The database lives on the native Linux filesystem for SQLite WAL safety.
$argumentLine='-d '+$Distribution+' -- bash "'+$linuxRoot+'/scripts/launch_combined_linux.sh"' 
$api=Start-Process wsl.exe -ArgumentList $argumentLine -WindowStyle Hidden -RedirectStandardOutput (Join-Path $state 'api-launch.stdout.log') -RedirectStandardError (Join-Path $state 'api-launch.stderr.log') -PassThru
try {
    $ready=$false
    for ($i=0; $i -lt 60; $i++) {
        try {
            $response=Invoke-WebRequest 'http://127.0.0.1:8721/v1/status' -Headers @{Authorization='Bearer '+$env:PHYSIMESH_API_TOKEN} -TimeoutSec 2 -UseBasicParsing
            if ($response.StatusCode -eq 200) { $ready=$true; break }
        } catch { Start-Sleep -Milliseconds 500 }
        if ($api.HasExited) { throw 'Linux API process exited; inspect .runtime/api-launch.stderr.log' }
    }
    if (-not $ready) { throw 'Linux API did not become available' }
    $node=Start-Process node -ArgumentList 'server.mjs' -WorkingDirectory (Join-Path $root 'frontend') -WindowStyle Hidden -RedirectStandardOutput (Join-Path $state 'gateway.stdout.log') -RedirectStandardError (Join-Path $state 'gateway.stderr.log') -PassThru
    Write-Output "React gateway: http://127.0.0.1:5174 (process $($node.Id))"
    Write-Output "Guided Streamlit workbench: http://127.0.0.1:8712 (launcher $($api.Id))"
} catch {
    if (-not $api.HasExited) { Stop-Process -Id $api.Id -ErrorAction SilentlyContinue }
    throw
}
