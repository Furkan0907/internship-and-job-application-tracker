# ---------------------------------------------------------------------------
# API: Azure Functions on the Flex Consumption plan (scales to zero, free grant).
# The host storage is reached with the app's managed identity, so no storage
# connection string (a secret) appears in the app settings.
# ---------------------------------------------------------------------------

resource "azurerm_storage_account" "functions" {
  name                            = "${var.project}fn${random_string.suffix.result}"
  location                        = local.location
  resource_group_name             = local.rg_name
  account_tier                    = "Standard"
  account_replication_type        = "LRS"
  min_tls_version                 = "TLS1_2"
  allow_nested_items_to_be_public = false
  tags                            = local.tags
}

resource "azurerm_storage_container" "deployments" {
  name                  = "deployments"
  storage_account_id    = azurerm_storage_account.functions.id
  container_access_type = "private"
}

resource "azurerm_service_plan" "api" {
  name                = "${var.project}-plan"
  location            = local.location
  resource_group_name = local.rg_name
  os_type             = "Linux"
  sku_name            = "FC1"
  tags                = local.tags
}

locals {
  kv_ref = "@Microsoft.KeyVault(SecretUri=%s)"
}

resource "azurerm_function_app_flex_consumption" "api" {
  name                = "${var.project}-api-${random_string.suffix.result}"
  location            = local.location
  resource_group_name = local.rg_name
  service_plan_id     = azurerm_service_plan.api.id
  https_only          = true

  runtime_name           = "python"
  runtime_version        = "3.12"
  maximum_instance_count = 40
  instance_memory_in_mb  = 2048

  storage_container_type      = "blobContainer"
  storage_container_endpoint  = "${azurerm_storage_account.functions.primary_blob_endpoint}${azurerm_storage_container.deployments.name}"
  storage_authentication_type = "SystemAssignedIdentity"

  identity {
    type = "SystemAssigned"
  }

  site_config {
    minimum_tls_version = "1.2"
    cors {
      allowed_origins = [
        "https://${azurerm_static_web_app.web.default_host_name}",
        var.local_dev_origin,
      ]
    }
  }

  app_settings = {
    # Identity-based host storage. The empty value stops the provider from adding a
    # connection string of its own, which would take precedence over the identity.
    AzureWebJobsStorage              = ""
    AzureWebJobsStorage__accountName = azurerm_storage_account.functions.name

    ENTRA_TENANT_ID = data.azurerm_client_config.current.tenant_id
    ENTRA_CLIENT_ID = azuread_application.app.client_id
    AWS_REGION      = local.aws.region
    TABLE_NAME      = local.aws.table_name
    BUCKET_NAME     = local.aws.bucket_name

    # Secrets are not stored here: these are references the platform resolves from
    # Key Vault with the app's managed identity.
    AWS_ACCESS_KEY_ID     = format(local.kv_ref, azurerm_key_vault_secret.aws_access_key_id.versionless_id)
    AWS_SECRET_ACCESS_KEY = format(local.kv_ref, azurerm_key_vault_secret.aws_secret_access_key.versionless_id)
  }

  tags = local.tags

  lifecycle {
    # The provider drops the empty value when reading, which would show up as a
    # change in every plan.
    ignore_changes = [app_settings["AzureWebJobsStorage"]]
  }
}

# Host storage and deployment package access through the managed identity.
resource "azurerm_role_assignment" "function_storage" {
  scope                = azurerm_storage_account.functions.id
  role_definition_name = "Storage Blob Data Owner"
  principal_id         = azurerm_function_app_flex_consumption.api.identity[0].principal_id
  principal_type       = "ServicePrincipal"
}
