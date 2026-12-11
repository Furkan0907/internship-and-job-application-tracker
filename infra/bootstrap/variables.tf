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

# Public numeric ids: https://api.github.com/repos/<owner>/<repo> ("id" and "owner.id").
variable "github_owner_id" {
  description = "Numeric GitHub id of the repository owner."
  type        = string
  default     = "151582567"
}

variable "github_repo_id" {
  description = "Numeric GitHub id of the repository."
  type        = string
  default     = "1490297459"
}

locals {
  tags = {
    project    = var.project
    managed_by = "terraform"
    stack      = "bootstrap"
  }

  # Subject claims GitHub puts in the OIDC token. Repositories created after
  # 15 July 2026 use the immutable form, which includes the owner and repository ids:
  #   repo:OWNER@OWNER_ID/REPO@REPO_ID:...
  github_owner = split("/", var.github_repo)[0]
  github_name  = split("/", var.github_repo)[1]
  oidc_repo    = "repo:${local.github_owner}@${var.github_owner_id}/${local.github_name}@${var.github_repo_id}"

  oidc_sub_pull_request = "${local.oidc_repo}:pull_request"
  oidc_sub_main         = "${local.oidc_repo}:ref:refs/heads/main"
}
