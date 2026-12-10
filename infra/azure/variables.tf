variable "project" {
  description = "Name prefix for every resource."
  type        = string
  default     = "applytrack"
}

variable "state_bucket" {
  description = "S3 bucket holding the Terraform state (TF_STATE_BUCKET). Used to read the aws stack outputs."
  type        = string
}

variable "location" {
  description = "Azure region for the API, Key Vault and storage (Frankfurt, next to the AWS region)."
  type        = string
  default     = "germanywestcentral"
}

variable "static_web_app_location" {
  description = <<-EOT
    Region of the Static Web App resource. Only a few regions offer it, and West Europe
    does not accept new customers. The files themselves are served from a global network.
  EOT
  type        = string
  default     = "eastus2"
}

variable "local_dev_origin" {
  description = "Front-end dev server origin allowed to sign in and call the API."
  type        = string
  default     = "http://localhost:5173"
}

locals {
  tags = {
    project    = var.project
    managed_by = "terraform"
    stack      = "azure"
  }
  entra_tags = ["project:${var.project}", "managed_by:terraform", "stack:azure"]
}
