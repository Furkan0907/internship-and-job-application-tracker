# Not secrets: these end up in the public front-end config.
output "web_url" {
  value = "https://${azurerm_static_web_app.web.default_host_name}"
}

output "api_base_url" {
  value = "https://${azurerm_function_app_flex_consumption.api.default_hostname}/api"
}

output "client_id" {
  value = azuread_application.app.client_id
}

output "tenant_id" {
  value = data.azurerm_client_config.current.tenant_id
}

output "function_app_name" {
  value = azurerm_function_app_flex_consumption.api.name
}

output "static_web_app_name" {
  value = azurerm_static_web_app.web.name
}

output "resource_group_name" {
  value = local.rg_name
}

output "key_vault_name" {
  value = azurerm_key_vault.main.name
}
