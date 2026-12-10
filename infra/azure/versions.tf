terraform {
  required_version = ">= 1.10"

  # Partial configuration: terraform init -backend-config="bucket=<TF_STATE_BUCKET>"
  # The azure stack keeps its state in the same private S3 bucket as the aws stack.
  backend "s3" {
    key          = "azure/terraform.tfstate"
    region       = "eu-central-1"
    encrypt      = true
    use_lockfile = true
  }

  required_providers {
    azurerm = {
      source  = "hashicorp/azurerm"
      version = "~> 4.0"
    }
    azuread = {
      source  = "hashicorp/azuread"
      version = "~> 3.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.0"
    }
    time = {
      source  = "hashicorp/time"
      version = "~> 0.12"
    }
  }
}

# subscription_id comes from the ARM_SUBSCRIPTION_ID environment variable.
provider "azurerm" {
  features {
    key_vault {
      # Remove the vault completely on destroy so nothing is left in soft-deleted state.
      purge_soft_delete_on_destroy    = true
      recover_soft_deleted_key_vaults = true
    }
  }

  # Providers were registered once by the bootstrap stack; CI identities are scoped
  # to the resource group and cannot register providers on the subscription.
  resource_provider_registrations = "none"
}

provider "azuread" {}
