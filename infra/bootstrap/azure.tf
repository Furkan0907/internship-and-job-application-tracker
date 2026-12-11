data "azurerm_client_config" "current" {}

data "azuread_client_config" "current" {}

# The resource group is created here so the CI identities can be scoped to it
# instead of the whole subscription. The azure stack places everything inside it.
resource "azurerm_resource_group" "main" {
  name     = "${var.project}-rg"
  location = var.azure_location
  tags     = local.tags
}

# Microsoft Graph, used to grant the CI identities directory permissions.
data "azuread_service_principal" "msgraph" {
  client_id = "00000003-0000-0000-c000-000000000000"
}

locals {
  github_identities = {
    plan = {
      subject     = local.oidc_sub_pull_request
      graph_role  = "Application.Read.All"
      azure_roles = ["Reader", "Key Vault Secrets User"]
    }
    deploy = {
      subject    = local.oidc_sub_main
      graph_role = "Application.ReadWrite.OwnedBy"
      azure_roles = [
        "Contributor",
        "Role Based Access Control Administrator",
        "Key Vault Secrets Officer",
      ]
    }
  }

  github_role_assignments = merge([
    for name, cfg in local.github_identities : {
      for role in cfg.azure_roles : "${name}/${role}" => { identity = name, role = role }
    }
  ]...)
}

resource "azuread_application" "github" {
  for_each = local.github_identities

  display_name = "github-${var.project}-${each.key}"
  owners       = [data.azuread_client_config.current.object_id]
  tags         = ["project:${var.project}", "managed_by:terraform", "stack:bootstrap"]
}

resource "azuread_service_principal" "github" {
  for_each = local.github_identities

  client_id = azuread_application.github[each.key].client_id
  owners    = [data.azuread_client_config.current.object_id]
  tags      = ["project:${var.project}", "managed_by:terraform", "stack:bootstrap"]
}

resource "azuread_application_federated_identity_credential" "github" {
  for_each = local.github_identities

  application_id = azuread_application.github[each.key].id
  display_name   = "github-${each.key}"
  audiences      = ["api://AzureADTokenExchange"]
  issuer         = "https://token.actions.githubusercontent.com"
  subject        = each.value.subject
}

# Admin-consented Graph application permission.
resource "azuread_app_role_assignment" "github_graph" {
  for_each = local.github_identities

  app_role_id         = data.azuread_service_principal.msgraph.app_role_ids[each.value.graph_role]
  principal_object_id = azuread_service_principal.github[each.key].object_id
  resource_object_id  = data.azuread_service_principal.msgraph.object_id
}

resource "azurerm_role_assignment" "github" {
  for_each = local.github_role_assignments

  scope                = azurerm_resource_group.main.id
  role_definition_name = each.value.role
  principal_id         = azuread_service_principal.github[each.value.identity].object_id
  principal_type       = "ServicePrincipal"
}

# The azure stack looks up the deploy identity and its owners; OwnedBy alone does
# not guarantee read access to them.
resource "azuread_app_role_assignment" "github_deploy_graph_read" {
  app_role_id         = data.azuread_service_principal.msgraph.app_role_ids["Application.Read.All"]
  principal_object_id = azuread_service_principal.github["deploy"].object_id
  resource_object_id  = data.azuread_service_principal.msgraph.object_id
}

# Lets the person who bootstraps the project also run the azure stack locally: being
# subscription owner does not include access to Key Vault secret values.
# Kept here so the azure stack does not depend on who runs Terraform.
resource "azurerm_role_assignment" "owner_kv_secrets" {
  scope                = azurerm_resource_group.main.id
  role_definition_name = "Key Vault Secrets Officer"
  principal_id         = data.azurerm_client_config.current.object_id
}

# terraform plan refreshes the Function App, its storage account and the Static Web App.
# For these the provider also calls "list" operations, which are POST requests that the
# built-in Reader role does not include. They return keys, so the role holds only the
# exact operations needed; it cannot change any resource.
resource "azurerm_role_definition" "plan_refresh" {
  name        = "${var.project}-terraform-plan-refresh"
  scope       = azurerm_resource_group.main.id
  description = "List operations terraform plan needs on top of Reader."

  permissions {
    actions = [
      "Microsoft.Storage/storageAccounts/listKeys/action",
      "Microsoft.Web/sites/config/list/action",
      "Microsoft.Web/staticSites/listAppSettings/action",
      "Microsoft.Web/staticSites/listSecrets/action",
    ]
  }

  assignable_scopes = [azurerm_resource_group.main.id]
}

resource "azurerm_role_assignment" "plan_refresh" {
  scope              = azurerm_resource_group.main.id
  role_definition_id = azurerm_role_definition.plan_refresh.role_definition_resource_id
  principal_id       = azuread_service_principal.github["plan"].object_id
  principal_type     = "ServicePrincipal"
}
