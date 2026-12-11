import io

import pytest
from botocore.exceptions import ClientError

import handler
from pdf_factory import SAMPLE_CV_LINES, make_pdf

BUCKET = "applytrack-cv-test"
USER = "user-1"
APP = "app-1"
KEY = f"cv/{USER}/{APP}/0b7e1c2a-1111-4222-8333-944455556666.pdf"


class FakeS3:
    def __init__(self, objects):
        self.objects = dict(objects)
        self.deleted = []

    def get_object(self, Bucket, Key):
        data = self.objects[(Bucket, Key)]
        return {"Body": io.BytesIO(data), "ContentLength": len(data)}

    def delete_object(self, Bucket, Key):
        self.deleted.append((Bucket, Key))
        self.objects.pop((Bucket, Key), None)


class FakeTable:
    """Implements just the conditional update the handler performs."""

    def __init__(self, items):
        self.items = {(i["userId"], i["applicationId"]): i for i in items}

    def update_item(self, Key, ExpressionAttributeValues, **_):
        item = self.items.get((Key["userId"], Key["applicationId"]))
        values = ExpressionAttributeValues
        if item is None or item.get("cv", {}).get("key") != values[":key"]:
            raise ClientError(
                {"Error": {"Code": "ConditionalCheckFailedException", "Message": "x"}},
                "UpdateItem",
            )
        item["cv"].update(
            status=values[":status"],
            atsScore=values[":score"],
            issues=values[":issues"],
            checkedAt=values[":now"],
        )


def make_item(cv_key=KEY):
    return {
        "userId": USER,
        "applicationId": APP,
        "company": "Example Corp",
        "cv": {"key": cv_key, "status": "pending"},
    }


def s3_event(key=KEY):
    return {"s3": {"bucket": {"name": BUCKET}, "object": {"key": key}}}


def run(data, item=None, key=KEY):
    s3 = FakeS3({(BUCKET, key): data})
    table = FakeTable([item if item is not None else make_item(key)])
    outcome = handler.process_record(s3_event(key), s3, table)
    stored = table.items.get((USER, APP))
    return outcome, s3, stored


def test_good_cv_is_scored_and_saved():
    outcome, s3, stored = run(make_pdf([SAMPLE_CV_LINES]))
    assert outcome == "scored"
    assert stored["cv"]["status"] == "passed"
    assert stored["cv"]["atsScore"] == 100
    assert stored["cv"]["issues"] == []
    assert stored["cv"]["checkedAt"].endswith("Z")
    assert s3.deleted == []


def test_scanned_cv_needs_attention():
    outcome, _, stored = run(make_pdf([[]]))
    assert outcome == "scored"
    assert stored["cv"]["status"] == "needs_attention"
    assert stored["cv"]["atsScore"] == 10


@pytest.mark.parametrize(
    "data, message",
    [
        (b"MZ\x90\x00 not a pdf at all", "not a valid PDF"),
        (b"%PDF-1.4\ngarbage that pypdf cannot parse", "could not be read"),
        (b"%PDF-1.4\n" + b"0" * (5 * 1024 * 1024), "larger than 5 MB"),
    ],
)
def test_invalid_files_are_deleted_and_rejected(data, message):
    outcome, s3, stored = run(data)
    assert outcome == "rejected"
    assert s3.deleted == [(BUCKET, KEY)]
    assert stored["cv"]["status"] == "rejected"
    assert stored["cv"]["atsScore"] is None
    assert message in stored["cv"]["issues"][0]


def test_deleted_application_is_ignored():
    s3 = FakeS3({(BUCKET, KEY): make_pdf([SAMPLE_CV_LINES])})
    outcome = handler.process_record(s3_event(), s3, FakeTable([]))
    assert outcome == "stale"


def test_result_for_an_older_upload_does_not_overwrite_newer_cv():
    newer = KEY.replace("0b7e1c2a", "ffffffff")
    outcome, _, stored = run(make_pdf([SAMPLE_CV_LINES]), item=make_item(cv_key=newer))
    assert outcome == "stale"
    assert stored["cv"] == {"key": newer, "status": "pending"}


def test_keys_outside_the_cv_layout_are_skipped():
    s3 = FakeS3({})
    outcome = handler.process_record(s3_event("cv/whatever.pdf"), s3, FakeTable([]))
    assert outcome == "skipped"


def test_url_encoded_keys_are_decoded():
    encoded = KEY.replace("/", "%2F", 1)  # S3 events URL-encode object keys
    s3 = FakeS3({(BUCKET, KEY): make_pdf([SAMPLE_CV_LINES])})
    table = FakeTable([make_item()])
    assert handler.process_record(s3_event(encoded), s3, table) == "scored"
