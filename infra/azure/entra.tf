# ---------------------------------------------------------------------------
# Microsoft Entra ID: one single-tenant app registration that is both the SPA
# (sign-in) and the API (exposes the access_as_user scope the backend checks).
# ---------------------------------------------------------------------------

# The GitHub deploy identity must own the app: its Graph permission
# (Application.ReadWrite.OwnedBy) only covers apps it owns.
data "azuread_service_principal" "github_deploy" {
  display_name = "github-${var.project}-deploy"
}

data "azuread_application" "github_deploy" {
  display_name = "github-${var.project}-deploy"
}

locals {
  # Same result for every identity that runs Terraform: the deploy identity plus the
  # person who bootstrapped the project (owner of the deploy app registration).
  app_owners = setunion(
    [data.azuread_service_principal.github_deploy.object_id],
    data.azuread_application.github_deploy.owners,
  )
  msgraph_app_id    = "00000003-0000-0000-c000-000000000000"
  msgraph_user_read = "e1fe6dd8-ba31-4d61-89e7-88639da4683d"
}

resource "random_uuid" "scope_access_as_user" {}

resource "azuread_application" "app" {
  display_name     = "ApplyTrack"
  sign_in_audience = "AzureADMyOrg"
  owners           = local.app_owners
  tags             = local.entra_tags

  api {
    # v2 tokens: issuer login.microsoftonline.com/<tenant>/v2.0, audience = client id.
    requested_access_token_version = 2

    oauth2_permission_scope {
      id                         = random_uuid.scope_access_as_user.result
      value                      = "access_as_user"
      type                       = "User"
      enabled                    = true
      admin_consent_display_name = "Access ApplyTrack"
      admin_consent_description  = "Lets the ApplyTrack web app call the ApplyTrack API on behalf of the signed-in user."
      user_consent_display_name  = "Access ApplyTrack"
      user_consent_description   = "Lets ApplyTrack read and change your job applications."
    }
  }

  single_page_application {
    redirect_uris = [
      "https://${azurerm_static_web_app.web.default_host_name}/",
      "https://${azurerm_static_web_app.web.default_host_name}/redirect.html",
      "${var.local_dev_origin}/",
      "${var.local_dev_origin}/redirect.html",
    ]
  }

  required_resource_access {
    resource_app_id = local.msgraph_app_id
    resource_access {
      id   = local.msgraph_user_read
      type = "Scope"
    }
  }

  lifecycle {
    # Managed by azuread_application_identifier_uri below (it needs the client id).
    ignore_changes = [identifier_uris]
  }
}

resource "azuread_application_identifier_uri" "app" {
  application_id = azuread_application.app.id
  identifier_uri = "api://${azuread_application.app.client_id}"
}

resource "azuread_service_principal" "app" {
  client_id = azuread_application.app.client_id
  owners    = local.app_owners
  tags      = local.entra_tags
}
