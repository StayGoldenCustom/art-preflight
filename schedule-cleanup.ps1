# Run the Preflight project's cleanup once a day from Google Cloud Scheduler.
# It permanently deletes stored Preflight files older than 14 days (verdicts and results are kept).
# Coltin's Magic Art Engine (Clean & Redraw, Vectorize, Logo Remix, art-cleanup) is a separate app and isn't touched.
#
# Run it yourself in a terminal (it asks for the key, which is never shown or saved to a file):
#   .\schedule-cleanup.ps1 -FunctionUrl https://<published Preflight address>/api/public/preflight/cleanup
# Use the published address, not the -dev preview.
# Safe to run again (for example after changing the key).
#
# Free: Cloud Scheduler gives 3 jobs per month per billing account; this uses 1.

param(
    [Parameter(Mandatory = $true)][string]$FunctionUrl,
    [string]$Project = "art-preflight",
    [string]$Region = "northamerica-northeast1",
    [string]$Job = "preflight-cleanup-daily",
    [string]$Schedule = "0 3 * * *",           # 3:00am every day
    [string]$TimeZone = "America/Halifax"
)

$ErrorActionPreference = "Continue"
$Gcloud = (Get-Command gcloud.cmd -ErrorAction SilentlyContinue).Source
if (-not $Gcloud) { $Gcloud = "$env:LOCALAPPDATA\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd" }
if (-not (Test-Path $Gcloud)) { throw "Google Cloud CLI not found." }

function Invoke-Gcloud {
    & $Gcloud @args 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw "gcloud $($args[0..2] -join ' ') failed" }
}

if ($FunctionUrl -notmatch '^https://[a-z0-9.-]+/api/public/preflight/cleanup/?$') {
    throw "FunctionUrl should look like https://<published address>/api/public/preflight/cleanup"
}
if ($FunctionUrl -match '-dev\.lovable\.app') {
    throw "That's the preview (-dev) address. Publish the project and use the live address."
}

# The key is read without echo and kept only in memory.
$secure = Read-Host "Paste the cleanup key you saved in Lovable (input hidden)" -AsSecureString
$key = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($secure))
if ($key.Length -lt 32) { throw "That key looks too short." }

Write-Host "Checking the cleanup is reachable (a wrong key must be refused, so nothing is deleted)..."
try {
    Invoke-WebRequest -Uri $FunctionUrl -Method Post -Headers @{ "x-internal-key" = "wrong-key-test" } `
        -ContentType "application/json" -Body "{}" -UseBasicParsing | Out-Null
    throw "The cleanup accepted a wrong key. Stop and tell Lovable before scheduling it."
} catch [System.Net.WebException] {
    $code = [int]$_.Exception.Response.StatusCode
    $body = (New-Object IO.StreamReader($_.Exception.Response.GetResponseStream())).ReadToEnd()
    if ($code -ne 401) { throw "Expected 401 for a wrong key, got $code. Check the URL and that the project is published." }
    if ($body -match "authorization header|Invalid JWT") {
        throw "Supabase blocked the call before it reached art-cleanup (verify_jwt is on). Ask Lovable to set verify_jwt = false for art-cleanup; it already checks x-internal-key itself."
    }
    Write-Host "OK: wrong key refused."
}

Invoke-Gcloud config set project $Project --quiet | Out-Null
Invoke-Gcloud services enable cloudscheduler.googleapis.com | Out-Null

& $Gcloud scheduler jobs describe $Job --location $Region --quiet 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
    Write-Host "Replacing the existing job..."
    Invoke-Gcloud scheduler jobs delete $Job --location $Region --quiet | Out-Null
}
Invoke-Gcloud scheduler jobs create http $Job `
    --location $Region `
    --schedule $Schedule --time-zone $TimeZone `
    --uri $FunctionUrl --http-method POST `
    --headers "x-internal-key=$key,Content-Type=application/json" `
    --message-body "{}" `
    --attempt-deadline 300s `
    --max-retry-attempts 2 `
    --description "Deletes Preflight files older than 14 days" | Out-Null
$key = $null

Write-Host ""
Write-Host "Scheduled: $Job runs daily at 3:00am Atlantic. Each run clears up to 100 old checks."
Write-Host "Next run and last result:"
Invoke-Gcloud scheduler jobs describe $Job --location $Region --format "value(scheduleTime,status.code,lastAttemptTime)"
