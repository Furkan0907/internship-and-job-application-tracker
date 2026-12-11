# Lists anything ApplyTrack-related still present on AWS or Azure. Empty sections mean clean.
# Note: the AWS tagging API can still show deleted resources for a few minutes.

$project = 'applytrack'
$region = 'eu-central-1'

function Show-Section($title, $lines) {
    $items = @($lines | Where-Object { $_ -and "$_".Trim() })
    if ($items.Count -eq 0) { Write-Host "[clean] $title" -ForegroundColor Green }
    else { Write-Host "[LEFT]  $title" -ForegroundColor Red; $items | ForEach-Object { Write-Host "        $_" } }
}

# --- AWS ---
Show-Section 'AWS tagged resources' (aws resourcegroupstaggingapi get-resources --region $region `
    --tag-filters "Key=project,Values=$project" --query 'ResourceTagMappingList[].ResourceARN' --output text)
Show-Section 'AWS S3 buckets' (aws s3api list-buckets `
    --query "Buckets[?starts_with(Name, '$project')].Name" --output text)
Show-Section 'AWS IAM roles' (aws iam list-roles `
    --query "Roles[?contains(RoleName, '$project')].RoleName" --output text)
Show-Section 'AWS IAM users' (aws iam list-users `
    --query "Users[?contains(UserName, '$project')].UserName" --output text)
Show-Section 'AWS OIDC providers' (aws iam list-open-id-connect-providers `
    --query "OpenIDConnectProviderList[?contains(Arn, 'token.actions.githubusercontent.com')].Arn" --output text)
Show-Section 'AWS log groups' (aws logs describe-log-groups --region $region `
    --log-group-name-prefix "/aws/lambda/$project" --query 'logGroups[].logGroupName' --output text)

# --- Azure ---
Show-Section 'Azure tagged resources' (az resource list --tag "project=$project" --query '[].id' -o tsv)
Show-Section 'Azure resource groups' (az group list --query "[?starts_with(name, '$project')].name" -o tsv)
Show-Section 'Azure soft-deleted key vaults' (az keyvault list-deleted --query "[?starts_with(name, '$project')].name" -o tsv)
Show-Section 'Entra app registrations' (az ad app list --all `
    --query "[?contains(displayName, '$project') || displayName=='ApplyTrack'].displayName" -o tsv)
Show-Section 'Azure custom roles' (az role definition list --custom-role-only true `
    --query "[?starts_with(roleName, '$project')].roleName" -o tsv)
