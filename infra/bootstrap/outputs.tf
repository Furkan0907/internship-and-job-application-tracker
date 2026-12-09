# Values to copy into GitHub > Settings > Secrets and variables > Actions > Variables.
# They are identifiers, not secrets.
output "github_variables" {
  value = {
    AWS_REGION             = var.aws_region
    AWS_ROLE_ARN_PLAN      = aws_iam_role.plan.arn
    AWS_ROLE_ARN_DEPLOY    = aws_iam_role.deploy.arn
    TF_STATE_BUCKET        = aws_s3_bucket.state.bucket
    AZURE_TENANT_ID        = data.azurerm_client_config.current.tenant_id
    AZURE_SUBSCRIPTION_ID  = data.azurerm_client_config.current.subscription_id
    AZURE_CLIENT_ID_PLAN   = azuread_application.github["plan"].client_id
    AZURE_CLIENT_ID_DEPLOY = azuread_application.github["deploy"].client_id
    AZURE_RESOURCE_GROUP   = azurerm_resource_group.main.name
  }
}
