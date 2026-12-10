"""AWS Lambda entry point: runs the ATS check when a CV lands in S3.

Trigger: S3 ObjectCreated events for keys cv/{userId}/{applicationId}/{uuid}.pdf
Result:  the application's `cv` map in DynamoDB gets status, atsScore, issues, checkedAt.
"""

import logging
import os
import re
from datetime import datetime, timezone
from urllib.parse import unquote_plus

from botocore.exceptions import ClientError

from pdf_text import UnreadablePdf, extract_text
from scoring import score_cv

log = logging.getLogger()
log.setLevel(logging.INFO)

MAX_UPLOAD_BYTES = 5 * 1024 * 1024
KEY_RE = re.compile(r"^cv/(?P<user>[^/]+)/(?P<app>[^/]+)/[0-9a-fA-F-]{36}\.pdf$")

_clients = {}


def _aws():
    """Create the AWS clients once per Lambda container."""
    if not _clients:
        import boto3

        _clients["s3"] = boto3.client("s3")
        _clients["table"] = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
    return _clients["s3"], _clients["table"]


def _now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _save(table, user_id, app_id, key, status, score, issues) -> bool:
    """Write the result only if the application still exists and still points at this file."""
    try:
        table.update_item(
            Key={"userId": user_id, "applicationId": app_id},
            UpdateExpression=(
                "SET cv.#status = :status, cv.atsScore = :score, "
                "cv.issues = :issues, cv.checkedAt = :now"
            ),
            ConditionExpression="attribute_exists(applicationId) AND cv.#key = :key",
            ExpressionAttributeNames={"#status": "status", "#key": "key"},
            ExpressionAttributeValues={
                ":status": status,
                ":score": score,
                ":issues": issues,
                ":now": _now(),
                ":key": key,
            },
        )
        return True
    except ClientError as err:
        if err.response["Error"]["Code"] == "ConditionalCheckFailedException":
            return False
        raise


def process_record(record, s3, table) -> str:
    """Handle one S3 event record. Returns scored | rejected | stale | skipped."""
    bucket = record["s3"]["bucket"]["name"]
    key = unquote_plus(record["s3"]["object"]["key"])

    match = KEY_RE.match(key)
    if not match:
        log.warning("Skipping object with unexpected key layout")
        return "skipped"
    user_id, app_id = match["user"], match["app"]

    obj = s3.get_object(Bucket=bucket, Key=key)
    size = obj["ContentLength"]
    data = obj["Body"].read(MAX_UPLOAD_BYTES + 1)

    problem = None
    if size > MAX_UPLOAD_BYTES:
        problem = "File is larger than 5 MB."
    elif not data.startswith(b"%PDF"):
        problem = "File is not a valid PDF."
    else:
        try:
            text, pages = extract_text(data)
        except UnreadablePdf:
            problem = "The PDF could not be read; it may be damaged or encrypted."

    if problem:
        # Untrusted upload: do not keep files that are not readable PDFs.
        s3.delete_object(Bucket=bucket, Key=key)
        saved = _save(table, user_id, app_id, key, "rejected", None, [problem])
        log.info("application=%s outcome=rejected saved=%s", app_id, saved)
        return "rejected" if saved else "stale"

    result = score_cv(text, pages, size)
    saved = _save(table, user_id, app_id, key, result.status, result.score, result.issues)
    log.info("application=%s outcome=%s score=%s saved=%s", app_id, result.status, result.score, saved)
    return "scored" if saved else "stale"


def handler(event, context):
    s3, table = _aws()
    outcomes = [process_record(record, s3, table) for record in event.get("Records", [])]
    return {"outcomes": outcomes}
