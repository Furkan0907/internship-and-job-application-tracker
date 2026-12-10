output "region" {
  value = var.aws_region
}

output "table_name" {
  value = aws_dynamodb_table.applications.name
}

output "bucket_name" {
  value = aws_s3_bucket.cv.bucket
}

output "lambda_name" {
  value = aws_lambda_function.ats_check.function_name
}

# Read by the azure stack (terraform_remote_state) and written to Key Vault.
output "api_access_key_id" {
  value     = aws_iam_access_key.api.id
  sensitive = true
}

output "api_secret_access_key" {
  value     = aws_iam_access_key.api.secret
  sensitive = true
}
