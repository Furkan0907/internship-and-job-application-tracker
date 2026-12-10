"""End-to-end check of the event-driven ATS flow on the real AWS stack.

Creates a throw-away application in DynamoDB, uploads a CV to S3 the same way the API will,
waits for the Lambda (triggered by the S3 event) to write the result, prints it and cleans up.

Usage (from the repository root, with AWS credentials):  python scripts/smoke_ats.py
"""

import subprocess
import sys
import time
import uuid
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "lambda" / "ats_check" / "tests"))
from pdf_factory import SAMPLE_CV_LINES, make_pdf  # noqa: E402

USER_ID = "smoke-test-user"


def tf_output(name: str) -> str:
    return subprocess.run(
        ["terraform", f"-chdir={ROOT / 'infra' / 'aws'}", "output", "-raw", name],
        check=True, capture_output=True, text=True,
    ).stdout.strip()


def run_case(table, s3, bucket, label, body):
    app_id = str(uuid.uuid4())
    key = f"cv/{USER_ID}/{app_id}/{uuid.uuid4()}.pdf"
    # Same order the API will use: record points at the key first, then the upload.
    table.put_item(Item={
        "userId": USER_ID, "applicationId": app_id,
        "company": "Smoke Test", "position": label,
        "cv": {"key": key, "status": "pending"},
    })
    s3.put_object(Bucket=bucket, Key=key, Body=body, ContentType="application/pdf")

    try:
        for _ in range(30):
            cv = table.get_item(Key={"userId": USER_ID, "applicationId": app_id})["Item"]["cv"]
            if cv["status"] != "pending":
                print(f"[{label}] status={cv['status']} score={cv.get('atsScore')} issues={cv.get('issues')}")
                exists = "Contents" in s3.list_objects_v2(Bucket=bucket, Prefix=key)
                print(f"[{label}] object still in S3: {exists}")
                return cv["status"]
            time.sleep(1)
        print(f"[{label}] TIMEOUT: still pending after 30 s")
        return "timeout"
    finally:
        table.delete_item(Key={"userId": USER_ID, "applicationId": app_id})
        s3.delete_object(Bucket=bucket, Key=key)


def main():
    region = tf_output("region")
    table = boto3.resource("dynamodb", region_name=region).Table(tf_output("table_name"))
    s3 = boto3.client("s3", region_name=region)
    bucket = tf_output("bucket_name")

    results = [
        run_case(table, s3, bucket, "good-cv", make_pdf([SAMPLE_CV_LINES])),
        run_case(table, s3, bucket, "scanned-cv", make_pdf([[]])),
        run_case(table, s3, bucket, "fake-pdf", b"this is not a pdf"),
    ]
    expected = ["passed", "needs_attention", "rejected"]
    ok = results == expected
    print("SMOKE TEST", "PASSED" if ok else f"FAILED (got {results}, expected {expected})")
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
