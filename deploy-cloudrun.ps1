# Deploy the artwork preflight service to Google Cloud Run.
#
# Before running (one time, done by you):
#   1. Install the Google Cloud CLI:   winget install Google.CloudSDK
#   2. Sign in:                         gcloud auth login
#   3. Create a project and link the billing account in the Cloud Console.
#   4. Add the Anthropic API key as a secret (paste it when prompted, then Enter, then Ctrl+Z, Enter):
#        gcloud secrets create anthropic-api-key --replication-policy=automatic --data-file=-
#
# Then:  .\deploy-cloudrun.ps1 -Project <your-project-id>
# Safe to run again for updates.

param(
    [Parameter(Mandatory = $true)][string]$Project,
    [string]$Region = "northamerica-northeast1",   # Montreal, keeps customer art in Canada
    [string]$Service = "sg-preflight",
    [string]$FileHosts = ".supabase.co;.lovable.cloud"   # where Lovable's signed file links come from (; separated: a comma would split the gcloud flag)
)

# Windows PowerShell 5.1 turns gcloud's informational stderr lines into errors,
# so failures are detected from exit codes instead, and gcloud.cmd is called
# directly (not the gcloud.ps1 wrapper).
$ErrorActionPreference = "Continue"
Set-Location -Path $PSScriptRoot
$Gcloud = (Get-Command gcloud.cmd -ErrorAction SilentlyContinue).Source
if (-not $Gcloud) { $Gcloud = "$env:LOCALAPPDATA\Google\Cloud SDK\google-cloud-sdk\bin\gcloud.cmd" }
if (-not (Test-Path $Gcloud)) { throw "Google Cloud CLI not found. Install it first (winget install Google.CloudSDK)." }

function Invoke-Gcloud {
    & $Gcloud @args 2>&1 | ForEach-Object { "$_" }
    if ($LASTEXITCODE -ne 0) { throw "gcloud $($args -join ' ') failed" }
}

Write-Host "Using project $Project in $Region"
Invoke-Gcloud config set project $Project --quiet

Write-Host "Turning on the Google services this needs..."
Invoke-Gcloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com

# Shared key Lovable sends with every request. Created once, never printed here.
& $Gcloud secrets describe preflight-service-key --quiet 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Creating the service key secret..."
    $bytes = New-Object byte[] 32
    [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
    $key = [Convert]::ToBase64String($bytes).Replace("+", "-").Replace("/", "_").TrimEnd("=")
    $tmp = New-TemporaryFile
    [IO.File]::WriteAllText($tmp, $key)
    Invoke-Gcloud secrets create preflight-service-key --replication-policy=automatic --data-file="$tmp"
    Remove-Item $tmp
}

$secrets = "PREFLIGHT_SERVICE_KEY=preflight-service-key:latest"
& $Gcloud secrets describe anthropic-api-key --quiet 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
    $secrets += ",ANTHROPIC_API_KEY=anthropic-api-key:latest"
} else {
    Write-Warning "No 'anthropic-api-key' secret yet. Deploying without the Claude visual review; checks still run. Add the secret and run this again to turn it on."
}

# Cloud Run runs as the default compute service account; let it read the secrets.
$number = (& $Gcloud projects describe $Project --format="value(projectNumber)")
$runAs = "$number-compute@developer.gserviceaccount.com"
# Newer projects run source builds as this same account; Google's documented role for that:
Invoke-Gcloud projects add-iam-policy-binding $Project --member="serviceAccount:$runAs" --role="roles/run.builder" --condition=None --quiet | Out-Null

foreach ($s in @("preflight-service-key", "anthropic-api-key")) {
    & $Gcloud secrets describe $s --quiet 2>&1 | Out-Null
    if ($LASTEXITCODE -eq 0) {
        Invoke-Gcloud secrets add-iam-policy-binding $s --member="serviceAccount:$runAs" --role="roles/secretmanager.secretAccessor" --quiet | Out-Null
    }
}

Write-Host "Building in Cloud Build and deploying (takes a few minutes)..."
# Request-based billing (CPU only while a check runs), scales to zero when idle.
# One check at a time per instance; up to 3 instances.
Invoke-Gcloud run deploy $Service `
    --source . `
    --region $Region `
    --allow-unauthenticated `
    --memory 2Gi --cpu 1 `
    --concurrency 1 --min-instances 0 --max-instances 3 `
    --timeout 180 `
    --set-env-vars "FILE_HOST_ALLOWLIST=$FileHosts" `
    --set-secrets $secrets `
    --quiet

# Keep only the two newest images so storage stays inside the free 0.5 GB.
& $Gcloud artifacts repositories describe cloud-run-source-deploy --location=$Region --quiet 2>&1 | Out-Null
if ($LASTEXITCODE -eq 0) {
    Invoke-Gcloud artifacts repositories set-cleanup-policies cloud-run-source-deploy --location=$Region --policy=cleanup-policy.json --no-dry-run --quiet | Out-Null
}

$url = (& $Gcloud run services describe $Service --region $Region --format="value(status.url)")
Write-Host ""
Write-Host "Deployed: $url"
Write-Host "Health check:"
Invoke-RestMethod "$url/health"
Write-Host ""
Write-Host "For Lovable secrets: PREFLIGHT_SERVICE_URL = $url"
Write-Host "PREFLIGHT_SERVICE_KEY: run this yourself and paste the value into Lovable:"
Write-Host "  gcloud secrets versions access latest --secret=preflight-service-key"
