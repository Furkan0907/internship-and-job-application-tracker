# Tears down every ApplyTrack resource on both clouds, in reverse creation order:
#   1. infra/azure   2. infra/aws   3. infra/bootstrap (state bucket, OIDC identities, resource group)
# Then runs check-leftovers.ps1.
# Usage (from the repository root):  ./scripts/destroy-all.ps1

$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot

$answer = Read-Host "This destroys ALL ApplyTrack resources on AWS and Azure. Type 'destroy' to continue"
if ($answer -ne 'destroy') { Write-Host 'Aborted.'; exit 1 }

$env:ARM_SUBSCRIPTION_ID = az account show --query id -o tsv

foreach ($stack in @('azure', 'aws', 'bootstrap')) {
    $dir = Join-Path $root "infra/$stack"
    if (-not (Test-Path (Join-Path $dir '.terraform'))) {
        Write-Host "== infra/$stack not initialised here, skipping" -ForegroundColor Yellow
        continue
    }
    Write-Host "== Destroying infra/$stack" -ForegroundColor Cyan
    terraform -chdir="$dir" destroy -auto-approve -input=false
    if ($LASTEXITCODE -ne 0) { throw "terraform destroy failed in infra/$stack" }
}

& (Join-Path $PSScriptRoot 'check-leftovers.ps1')
