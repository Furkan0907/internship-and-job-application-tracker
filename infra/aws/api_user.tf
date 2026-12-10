# ---------------------------------------------------------------------------
# Identity the Azure Functions API uses to reach AWS.
# The key pair is handed to the azure stack, which stores it in Key Vault;
# the Function App reads it through Key Vault references (never in plain settings).
# ---------------------------------------------------------------------------

resource "aws_iam_user" "api" {
  name = "${var.project}-api"
}

data "aws_iam_policy_document" "api" {
  statement {
    sid = "Applications"
    actions = [
      "dynamodb:GetItem",
      "dynamodb:PutItem",
      "dynamodb:UpdateItem",
      "dynamodb:DeleteItem",
      "dynamodb:Query",
    ]
    resources = [aws_dynamodb_table.applications.arn]
  }
  statement {
    sid       = "CvObjects"
    actions   = ["s3:PutObject", "s3:GetObject", "s3:DeleteObject"]
    resources = ["${aws_s3_bucket.cv.arn}/cv/*"]
  }
  statement {
    sid       = "ListCvsForCleanup"
    actions   = ["s3:ListBucket"]
    resources = [aws_s3_bucket.cv.arn]
    condition {
      test     = "StringLike"
      variable = "s3:prefix"
      values   = ["cv/*"]
    }
  }
}

resource "aws_iam_user_policy" "api" {
  name   = "${var.project}-api-policy"
  user   = aws_iam_user.api.name
  policy = data.aws_iam_policy_document.api.json
}

resource "aws_iam_access_key" "api" {
  user = aws_iam_user.api.name
}
