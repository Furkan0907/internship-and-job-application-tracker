variable "project" {
  description = "Name prefix for every resource."
  type        = string
  default     = "applytrack"
}

variable "aws_region" {
  description = "AWS region."
  type        = string
  default     = "eu-central-1"
}

variable "azure_location" {
  description = "Azure region. Static Web Apps is not offered in Germany, so West Europe is the closest option."
  type        = string
  default     = "westeurope"
}

variable "github_repo" {
  description = "GitHub repository in owner/name form. Used in the OIDC trust conditions."
  type        = string
  default     = "Furkan0907/internship-and-job-application-tracker"
}

locals {
  tags = {
    project    = var.project
    managed_by = "terraform"
    stack      = "bootstrap"
  }

  # Subject claims GitHub puts in the OIDC token.
  oidc_sub_pull_request = "repo:${var.github_repo}:pull_request"
  oidc_sub_main         = "repo:${var.github_repo}:ref:refs/heads/main"
}
