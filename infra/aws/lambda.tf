locals {
  lambda_name = "${var.project}-ats-check"
}

resource "aws_cloudwatch_log_group" "ats_check" {
  name              = "/aws/lambda/${local.lambda_name}"
  retention_in_days = 7
}

data "aws_iam_policy_document" "lambda_trust" {
  statement {
    actions = ["sts:AssumeRole"]
    principals {
      type        = "Service"
      identifiers = ["lambda.amazonaws.com"]
    }
  }
}

resource "aws_iam_role" "ats_check" {
  name               = "${local.lambda_name}-role"
  assume_role_policy = data.aws_iam_policy_document.lambda_trust.json
}

# Least privilege: its own log group, read/delete CVs in this bucket, update this table.
data "aws_iam_policy_document" "ats_check" {
  statement {
    sid       = "Logs"
    actions   = ["logs:CreateLogStream", "logs:PutLogEvents"]
    resources = ["${aws_cloudwatch_log_group.ats_check.arn}:*"]
  }
  statement {
    sid       = "ReadAndDeleteCvs"
    actions   = ["s3:GetObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.cv.arn}/cv/*"]
  }
  statement {
    sid       = "UpdateApplication"
    actions   = ["dynamodb:UpdateItem"]
    resources = [aws_dynamodb_table.applications.arn]
  }
}

resource "aws_iam_role_policy" "ats_check" {
  name   = "${local.lambda_name}-policy"
  role   = aws_iam_role.ats_check.id
  policy = data.aws_iam_policy_document.ats_check.json
}

resource "aws_lambda_function" "ats_check" {
  function_name    = local.lambda_name
  role             = aws_iam_role.ats_check.arn
  runtime          = "python3.12"
  handler          = "handler.handler"
  filename         = var.lambda_zip_path
  source_code_hash = filebase64sha256(var.lambda_zip_path)
  memory_size      = 256
  timeout          = 30

  environment {
    variables = {
      TABLE_NAME = aws_dynamodb_table.applications.name
    }
  }

  depends_on = [
    aws_cloudwatch_log_group.ats_check,
    aws_iam_role_policy.ats_check,
  ]
}

resource "aws_lambda_permission" "s3_invoke" {
  statement_id   = "AllowS3Invoke"
  action         = "lambda:InvokeFunction"
  function_name  = aws_lambda_function.ats_check.function_name
  principal      = "s3.amazonaws.com"
  source_arn     = aws_s3_bucket.cv.arn
  source_account = data.aws_caller_identity.current.account_id
}

data "aws_caller_identity" "current" {}
