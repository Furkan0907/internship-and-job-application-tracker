import json
from urllib.parse import parse_qs, urlparse

import boto3
import pytest
from moto import mock_aws

import api
from auth import AuthError
from files import CvFiles
from store import ApplicationStore

REGION = "eu-central-1"
BUCKET = "applytrack-cv-test"
TABLE = "applytrack-applications"
PDF = b"%PDF-1.4\n% tiny but enough for the API, which only checks the signature\n"

VALID = {
    "company": "Example Corp",
    "position": "Software Engineering Intern",
    "status": "applied",
    "appliedDate": "2026-12-01",
    "notes": "Referred by a friend",
}


class FakeValidator:
    """'Bearer user-a' -> 'user-a'; anything else is unauthorised."""

    def user_id(self, header):
        if not header or not header.startswith("Bearer user-"):
            raise AuthError("bad token")
        return header.removeprefix("Bearer ")


@pytest.fixture
def aws():
    with mock_aws():
        dynamodb = boto3.resource("dynamodb", region_name=REGION)
        table = dynamodb.create_table(
            TableName=TABLE,
            KeySchema=[
                {"AttributeName": "userId", "KeyType": "HASH"},
                {"AttributeName": "applicationId", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[
                {"AttributeName": "userId", "AttributeType": "S"},
                {"AttributeName": "applicationId", "AttributeType": "S"},
            ],
            BillingMode="PAY_PER_REQUEST",
        )
        s3 = boto3.client("s3", region_name=REGION)
        s3.create_bucket(Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": REGION})
        yield table, s3


@pytest.fixture
def deps(aws):
    table, s3 = aws
    return api.Deps(
        validator=FakeValidator(),
        store=ApplicationStore(table),
        files=CvFiles(s3, BUCKET),
    )


def call(deps, method, route, app_id=None, user="user-a", body=None, headers=None):
    hdrs = {"authorization": f"Bearer {user}"} if user else {}
    hdrs.update(headers or {})
    if isinstance(body, (dict, list)):
        body = json.dumps(body).encode()
    req = api.Request(method=method, route=route, app_id=app_id, headers=hdrs, body=body or b"")
    return api.handle(req, deps)


def create(deps, user="user-a", **changes):
    res = call(deps, "POST", "list", user=user, body={**VALID, **changes})
    assert res.status == 201, res.body
    return res.body


def s3_keys(deps):
    resp = deps.files.s3.list_objects_v2(Bucket=BUCKET)
    return [o["Key"] for o in resp.get("Contents", [])]


# --- authentication ---------------------------------------------------------

@pytest.mark.parametrize(
    "method, route, app_id",
    [("GET", "list", None), ("POST", "list", None), ("GET", "item", "x"),
     ("PUT", "item", "x"), ("DELETE", "item", "x"), ("POST", "cv", "x"), ("GET", "cv_link", "x")],
)
def test_every_route_requires_a_token(deps, method, route, app_id):
    res = call(deps, method, route, app_id=app_id, user=None)
    assert res.status == 401
    assert res.headers["WWW-Authenticate"] == "Bearer"


# --- create / list / get ----------------------------------------------------

def test_create_returns_the_new_application(deps):
    body = create(deps)
    assert body["company"] == "Example Corp"
    assert body["status"] == "applied"
    assert body["applicationId"]
    assert body["createdAt"] == body["updatedAt"]
    assert "userId" not in body
    assert body["cv"] is None


def test_list_returns_only_the_callers_applications(deps):
    create(deps, company="A")
    create(deps, company="B")
    create(deps, user="user-b", company="Other user's")
    res = call(deps, "GET", "list")
    assert res.status == 200
    assert sorted(a["company"] for a in res.body) == ["A", "B"]


def test_get_one(deps):
    app = create(deps)
    res = call(deps, "GET", "item", app["applicationId"])
    assert res.status == 200
    assert res.body["position"] == VALID["position"]


def test_another_users_application_is_not_found(deps):
    app = create(deps, user="user-b")
    for method in ("GET", "PUT", "DELETE"):
        res = call(deps, method, "item", app["applicationId"], body=VALID)
        assert res.status == 404, method


# --- validation -------------------------------------------------------------

@pytest.mark.parametrize(
    "changes, field",
    [
        ({"company": ""}, "company"),
        ({"company": "x" * 101}, "company"),
        ({"position": None}, "position"),
        ({"status": "hired"}, "status"),
        ({"appliedDate": "01.12.2026"}, "appliedDate"),
        ({"appliedDate": "2026-02-30"}, "appliedDate"),
        ({"notes": "x" * 2001}, "notes"),
        ({"notes": 5}, "notes"),
    ],
)
def test_invalid_fields_are_rejected(deps, changes, field):
    res = call(deps, "POST", "list", body={**VALID, **changes})
    assert res.status == 400
    assert field in res.body["fields"]


def test_body_must_be_a_json_object(deps):
    assert call(deps, "POST", "list", body=b"not json").status == 400
    assert call(deps, "POST", "list", body=["a"]).status == 400


def test_notes_are_optional_and_unknown_fields_ignored(deps):
    body = {k: v for k, v in VALID.items() if k != "notes"}
    res = call(deps, "POST", "list", body={**body, "userId": "someone-else", "isAdmin": True})
    assert res.status == 201
    app = res.body
    assert app["notes"] == ""
    assert "isAdmin" not in app
    assert call(deps, "GET", "item", app["applicationId"]).status == 200


# --- update / delete --------------------------------------------------------

def test_update_changes_fields_and_timestamp(deps):
    app = create(deps)
    res = call(deps, "PUT", "item", app["applicationId"], body={**VALID, "status": "interview"})
    assert res.status == 200
    assert res.body["status"] == "interview"
    assert res.body["createdAt"] == app["createdAt"]
    assert res.body["updatedAt"] >= app["updatedAt"]


def test_update_unknown_id_is_not_found(deps):
    assert call(deps, "PUT", "item", "missing", body=VALID).status == 404


def test_delete_removes_record_and_its_cv_files(deps):
    app = create(deps)
    other = create(deps)
    call(deps, "POST", "cv", app["applicationId"], body=PDF)
    call(deps, "POST", "cv", other["applicationId"], body=PDF)

    res = call(deps, "DELETE", "item", app["applicationId"])
    assert res.status == 204
    assert call(deps, "GET", "item", app["applicationId"]).status == 404
    keys = s3_keys(deps)
    assert len(keys) == 1 and other["applicationId"] in keys[0]


# --- CV upload and download link -------------------------------------------

def test_cv_upload_stores_file_and_marks_pending(deps):
    app = create(deps)
    res = call(deps, "POST", "cv", app["applicationId"], body=PDF,
               headers={"x-file-name": "My%20CV%20(final).pdf"})
    assert res.status == 202
    assert res.body["cv"]["status"] == "pending"
    assert res.body["cv"]["originalName"] == "My CV (final).pdf"
    assert "key" not in res.body["cv"]

    [key] = s3_keys(deps)
    assert key.startswith(f"cv/user-a/{app['applicationId']}/") and key.endswith(".pdf")
    assert "My CV" not in key  # the user's file name is never used as the key


def test_new_cv_replaces_the_old_file(deps):
    app = create(deps)
    call(deps, "POST", "cv", app["applicationId"], body=PDF)
    [first] = s3_keys(deps)
    call(deps, "POST", "cv", app["applicationId"], body=PDF)
    [second] = s3_keys(deps)
    assert first != second


@pytest.mark.parametrize(
    "body, status",
    [(b"", 400), (b"PK\x03\x04 a zip file", 400), (b"%PDF" + b"0" * (5 * 1024 * 1024), 413)],
)
def test_bad_uploads_are_rejected(deps, body, status):
    app = create(deps)
    assert call(deps, "POST", "cv", app["applicationId"], body=body).status == status
    assert s3_keys(deps) == []


def test_cv_upload_to_unknown_application_is_not_found(deps):
    assert call(deps, "POST", "cv", "missing", body=PDF).status == 404
    assert s3_keys(deps) == []


def test_download_link_is_short_lived(deps):
    app = create(deps)
    assert call(deps, "GET", "cv_link", app["applicationId"]).status == 404  # no CV yet
    call(deps, "POST", "cv", app["applicationId"], body=PDF)
    res = call(deps, "GET", "cv_link", app["applicationId"])
    assert res.status == 200
    query = parse_qs(urlparse(res.body["url"]).query)
    assert query["X-Amz-Expires"] == ["60"]
    assert res.body["expiresIn"] == 60


def test_ats_result_written_by_lambda_is_returned(deps, aws):
    table, _ = aws
    app = create(deps)
    call(deps, "POST", "cv", app["applicationId"], body=PDF)
    table.update_item(
        Key={"userId": "user-a", "applicationId": app["applicationId"]},
        UpdateExpression="SET cv.#s = :s, cv.atsScore = :score, cv.issues = :i",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": "passed", ":score": 85, ":i": ["No phone number found."]},
    )
    res = call(deps, "GET", "item", app["applicationId"])
    assert res.body["cv"]["atsScore"] == 85
    assert isinstance(res.body["cv"]["atsScore"], int)  # not Decimal, so it serialises to JSON
    json.dumps(res.body)
