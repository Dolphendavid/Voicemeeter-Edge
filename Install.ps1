$ErrorActionPreference = 'Stop'
$python = Get-Command python.exe -ErrorAction Stop
$exe = (& $python.Source -c 'import sys; print(sys.executable)' | Select-Object -Last 1)
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $exe)) { throw 'Install 64-bit Python from python.org first.' }
& $exe -c 'import struct; assert struct.calcsize("P")==8, "64-bit Python required"'
if ($LASTEXITCODE -ne 0) { throw '64-bit Python required.' }
$pythonw = Join-Path (Split-Path $exe) 'pythonw.exe'
if (-not (Test-Path $pythonw)) { throw 'pythonw.exe missing' }
& $exe (Join-Path $PSScriptRoot 'server.py') --check
if ($LASTEXITCODE -ne 0) { throw 'VoiceMeeter Remote DLL not found.' }
$user = [System.Security.Principal.WindowsIdentity]::GetCurrent().Name
$name = 'VoiceMeeter Edge'
$existing = Get-ScheduledTask -TaskName $name -ErrorAction SilentlyContinue
if ($existing) { Stop-ScheduledTask -TaskName $name }
$action = New-ScheduledTaskAction -Execute $pythonw -Argument ('"'+(Join-Path $PSScriptRoot 'server.py')+'"') -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $user
$trigger.Delay = 'PT30S'
$principal = New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) -MultipleInstances IgnoreNew -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -Hidden
Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Principal $principal -Settings $settings -Force | Out-Null
Start-ScheduledTask -TaskName $name
$ready = $false
for ($i=0; $i -lt 15; $i++) {
  Start-Sleep -Seconds 1
  try { $r = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8765/' -TimeoutSec 2; if ($r.StatusCode -eq 200) { $ready=$true; break } } catch {}
}
if (-not $ready) { throw 'Task registered but server did not respond. Check widget.log and Task Scheduler.' }
Write-Host 'Server responding. Open http://127.0.0.1:8765/ and verify CONNECTED.' 
