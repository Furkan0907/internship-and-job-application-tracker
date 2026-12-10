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

variable "lambda_zip_path" {
  description = "Path to the ATS Lambda package built by scripts/build_lambda.py."
  type        = string
  default     = "../../dist/ats_check.zip"
}

variable "cv_retention_days" {
  description = "Uploaded CVs are deleted automatically after this many days."
  type        = number
  default     = 30
}
