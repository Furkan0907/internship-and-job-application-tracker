# Tears down every ApplyTrack resource on both clouds, in reverse creation order:
#   1. infra/azure   2. infra/aws   3. infra/bootstrap (state bucket, OIDC identities, resource group)
# Then runs check-leftovers.ps1.
# Usage (from the repository root, signed in with az and aws):  ./scripts/destroy-all.ps1

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

# Fail before touching anything if one of the sign-ins has expired: stopping half way
# would leave one cloud running.
$accountId = aws sts get-caller-identity --query Account --output text
if ($LASTEXITCODE -ne 0) { throw 'Not signed in to AWS. Run: aws login' }
$subscriptionId = az account show --query id -o tsv
if ($LASTEXITCODE -ne 0) { throw 'Not signed in to Azure. Run: az login' }

$env:ARM_SUBSCRIPTION_ID = $subscriptionId
$stateBucket = "applytrack-tfstate-$accountId"

# The aws stack reads the hash of this file even when destroying.
if (-not (Test-Path (Join-Path $root 'dist/ats_check.zip'))) {
    throw 'dist/ats_check.zip is missing. Run: python scripts/build_lambda.py'
}

$answer = Read-Host "This destroys ALL ApplyTrack resources on AWS and Azure. Type 'destroy' to continue"
if ($answer -ne 'destroy') { Write-Host 'Aborted.'; exit 1 }

foreach ($stack in @('azure', 'aws', 'bootstrap')) {
    $dir = Join-Path $root "infra/$stack"
    Write-Host "== Destroying infra/$stack" -ForegroundColor Cyan

    $initArgs = @('init', '-input=false')
    if ($stack -ne 'bootstrap') { $initArgs += "-backend-config=bucket=$stateBucket" }
    terraform "-chdir=$dir" @initArgs
    if ($LASTEXITCODE -ne 0) { throw "terraform init failed in infra/$stack" }

    $destroyArgs = @('destroy', '-auto-approve', '-input=false')
    if ($stack -eq 'azure') { $destroyArgs += "-var=state_bucket=$stateBucket" }
    terraform "-chdir=$dir" @destroyArgs
    if ($LASTEXITCODE -ne 0) { throw "terraform destroy failed in infra/$stack" }
}

& (Join-Path $PSScriptRoot 'check-leftovers.ps1')
