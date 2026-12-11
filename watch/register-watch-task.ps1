# Registers the Preflight folder watch as a Windows scheduled task for the current user.
# Runs watch_folders.py every 10 minutes while you're signed in. Remove it with:
#   Unregister-ScheduledTask -TaskName "Preflight folder watch" -Confirm:$false
$py = Join-Path (Split-Path (Get-Command python).Source) "pythonw.exe"   # no console window every 10 minutes
$script = Join-Path $PSScriptRoot "watch_folders.py"
$action = New-ScheduledTaskAction -Execute $py -Argument "`"$script`"" -WorkingDirectory $PSScriptRoot
$trigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes 10)
$settings = New-ScheduledTaskSettingsSet -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 30) -StartWhenAvailable
Register-ScheduledTask -TaskName "Preflight folder watch" -Action $action -Trigger $trigger -Settings $settings `
    -Description "Preflight new files in the Dropbox screen print and DTF folders" -Force | Out-Null
Write-Host "Registered 'Preflight folder watch' (every 10 minutes). Report: $PSScriptRoot\report.html"
