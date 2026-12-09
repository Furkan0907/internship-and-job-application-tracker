terraform {
  required_version = ">= 1.10"

  # Local state on purpose: this stack creates the remote state bucket itself.
  # See README, "Resources created by hand, and why".

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 3.0"
    }
  }
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = local.tags
  }
}

# subscription_id comes from the ARM_SUBSCRIPTION_ID environment variable.
provider "azurerm" {
  features {}

  resource_provider_registrations = "none"
  resource_providers_to_register = [
    "Microsoft.KeyVault",
    "Microsoft.Storage",
    "Microsoft.Web",
  ]
}

provider "azuread" {}
