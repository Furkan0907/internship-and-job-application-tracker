# ---------------------------------------------------------------------------
# DynamoDB: one item per application, partitioned by the Entra user id (oid)
# ---------------------------------------------------------------------------

resource "aws_dynamodb_table" "applications" {
  name           = "${var.project}-applications"
  billing_mode   = "PROVISIONED"
  read_capacity  = 5 # inside the always-free tier
  write_capacity = 5
  hash_key       = "userId"
  range_key      = "applicationId"

  attribute {
    name = "userId"
    type = "S"
  }

  attribute {
    name = "applicationId"
    type = "S"
  }
}

# ---------------------------------------------------------------------------
# S3: private bucket for uploaded CVs
# ---------------------------------------------------------------------------

resource "random_id" "bucket_suffix" {
  byte_length = 4
}

resource "aws_s3_bucket" "cv" {
  bucket = "${var.project}-cv-${random_id.bucket_suffix.hex}"

  # Uploaded CVs are disposable demo data; lets terraform destroy remove the bucket.
  force_destroy = true
}

resource "aws_s3_bucket_public_access_block" "cv" {
  bucket                  = aws_s3_bucket.cv.id
  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "cv" {
  bucket = aws_s3_bucket.cv.id
  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "cv" {
  bucket = aws_s3_bucket.cv.id
  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "cv" {
  bucket = aws_s3_bucket.cv.id

  rule {
    id     = "expire-cvs"
    status = "Enabled"
    filter {
      prefix = "cv/"
    }
    expiration {
      days = var.cv_retention_days
    }
  }

  rule {
    id     = "abort-incomplete-uploads"
    status = "Enabled"
    filter {}
    abort_incomplete_multipart_upload {
      days_after_initiation = 1
    }
  }
}

data "aws_iam_policy_document" "cv_tls_only" {
  statement {
    sid     = "DenyInsecureTransport"
    effect  = "Deny"
    actions = ["s3:*"]
    resources = [
      aws_s3_bucket.cv.arn,
      "${aws_s3_bucket.cv.arn}/*",
    ]
    principals {
      type        = "*"
      identifiers = ["*"]
    }
    condition {
      test     = "Bool"
      variable = "aws:SecureTransport"
      values   = ["false"]
    }
  }
}

resource "aws_s3_bucket_policy" "cv" {
  bucket     = aws_s3_bucket.cv.id
  policy     = data.aws_iam_policy_document.cv_tls_only.json
  depends_on = [aws_s3_bucket_public_access_block.cv]
}

# New PDFs under cv/ trigger the ATS Lambda (event-driven, not HTTP).
resource "aws_s3_bucket_notification" "cv" {
  bucket = aws_s3_bucket.cv.id

  lambda_function {
    lambda_function_arn = aws_lambda_function.ats_check.arn
    events              = ["s3:ObjectCreated:*"]
    filter_prefix       = "cv/"
    filter_suffix       = ".pdf"
  }

  depends_on = [aws_lambda_permission.s3_invoke]
}
