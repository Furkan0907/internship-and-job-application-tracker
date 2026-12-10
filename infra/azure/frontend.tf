# Static hosting for the single-page front end (Free tier).
resource "azurerm_static_web_app" "web" {
  name                = "${var.project}-web"
  location            = var.static_web_app_location
  resource_group_name = local.rg_name
  sku_tier            = "Free"
  sku_size            = "Free"
  tags                = local.tags
}
