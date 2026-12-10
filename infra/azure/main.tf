# The resource group is created by infra/bootstrap (CI identities are scoped to it).
data "azurerm_resource_group" "main" {
  name = "${var.project}-rg"
}

data "azurerm_client_config" "current" {}

# Outputs of the aws stack: table, bucket, region and the API's AWS key pair.
data "terraform_remote_state" "aws" {
  backend = "s3"
  config = {
    bucket = var.state_bucket
    key    = "aws/terraform.tfstate"
    region = "eu-central-1"
  }
}

locals {
  aws      = data.terraform_remote_state.aws.outputs
  location = var.location
  rg_name  = data.azurerm_resource_group.main.name
}

# Short suffix for names that must be globally unique.
resource "random_string" "suffix" {
  length  = 6
  special = false
  upper   = false
}
