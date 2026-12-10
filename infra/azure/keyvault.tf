resource "azurerm_key_vault" "main" {
  name                       = "${var.project}-kv-${random_string.suffix.result}"
  location                   = local.location
  resource_group_name        = local.rg_name
  tenant_id                  = data.azurerm_client_config.current.tenant_id
  sku_name                   = "standard"
  rbac_authorization_enabled = true
  soft_delete_retention_days = 7
  purge_protection_enabled   = false # allows a clean terraform destroy
  tags                       = local.tags
}

# Whoever runs Terraform (you locally, or the GitHub deploy identity) writes the secrets.
resource "azurerm_role_assignment" "kv_terraform_writer" {
  scope                = azurerm_key_vault.main.id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = data.azurerm_client_config.current.object_id
}

# The Function App's managed identity may only read secrets.
resource "azurerm_role_assignment" "kv_function_reader" {
  scope                = azurerm_key_vault.main.id
  role_definition_name = "Key Vault Secrets User"
  principal_id         = azurerm_function_app_flex_consumption.api.identity[0].principal_id
  principal_type       = "ServicePrincipal"
}

# New role assignments take a short while to apply.
resource "time_sleep" "kv_rbac" {
  depends_on      = [azurerm_role_assignment.kv_terraform_writer]
  create_duration = "60s"
}

# The AWS key pair of the least-privilege applytrack-api IAM user.
resource "azurerm_key_vault_secret" "aws_access_key_id" {
  name         = "aws-access-key-id"
  value        = local.aws.api_access_key_id
  key_vault_id = azurerm_key_vault.main.id
  depends_on   = [time_sleep.kv_rbac]
}

resource "azurerm_key_vault_secret" "aws_secret_access_key" {
  name         = "aws-secret-access-key"
  value        = local.aws.api_secret_access_key
  key_vault_id = azurerm_key_vault.main.id
  depends_on   = [time_sleep.kv_rbac]
}
