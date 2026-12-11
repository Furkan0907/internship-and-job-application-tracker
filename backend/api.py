"""Request handling, independent of the Azure Functions runtime so it can be unit tested."""

import json
import logging
from dataclasses import dataclass, field
from decimal import Decimal
from urllib.parse import unquote

from auth import AuthError
from files import LINK_SECONDS, MAX_CV_BYTES
from validation import ValidationError, clean_application

log = logging.getLogger(__name__)

PUBLIC_CV_FIELDS = ("status", "atsScore", "issues", "checkedAt", "originalName", "uploadedAt")


@dataclass
class Request:
    method: str
    route: str  # list | item | cv | cv_link
    app_id: str | None
    headers: dict  # lower-case names
    body: bytes = b""


@dataclass
class Response:
    status: int
    body: object = None
    headers: dict = field(default_factory=dict)


@dataclass
class Deps:
    validator: object
    store: object
    files: object


def _plain(value):
    """DynamoDB returns numbers as Decimal; turn them into int/float for JSON."""
    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def to_public(item: dict) -> dict:
    """Shape a stored item for the client: no userId, no internal S3 key."""
    out = {k: _plain(v) for k, v in item.items() if k not in ("userId", "cv")}
    out.setdefault("notes", "")
    cv = item.get("cv")
    out["cv"] = {k: _plain(cv[k]) for k in PUBLIC_CV_FIELDS if k in cv} if cv else None
    return out


def _error(status: int, message: str, **extra) -> Response:
    return Response(status, {"error": message, **extra})


NOT_FOUND = ("Application not found.",)


def _json_body(req: Request):
    try:
        return json.loads(req.body or b"null")
    except (ValueError, UnicodeDecodeError):
        raise ValidationError({"body": "Body must be valid JSON."}) from None


def _file_name(req: Request) -> str:
    raw = unquote(req.headers.get("x-file-name", "") or "")
    name = raw.replace("\\", "/").rsplit("/", 1)[-1]
    name = "".join(ch for ch in name if ch.isprintable()).strip()[:100]
    return name or "cv.pdf"


def handle(req: Request, deps: Deps) -> Response:
    try:
        user = deps.validator.user_id(req.headers.get("authorization"))
    except AuthError as exc:
        log.info("Unauthorised request: %s", exc)
        return Response(401, {"error": "Unauthorized"}, {"WWW-Authenticate": "Bearer"})

    try:
        return _route(req, deps, user)
    except ValidationError as exc:
        return _error(400, "Invalid input.", fields=exc.fields)


def _route(req: Request, deps: Deps, user: str) -> Response:
    store, files = deps.store, deps.files
    key = (req.route, req.method)

    if key == ("list", "GET"):
        items = sorted(store.list(user), key=lambda i: i.get("appliedDate", ""), reverse=True)
        return Response(200, [to_public(i) for i in items])

    if key == ("list", "POST"):
        return Response(201, to_public(store.create(user, clean_application(_json_body(req)))))

    if key == ("item", "GET"):
        item = store.get(user, req.app_id)
        return Response(200, to_public(item)) if item else _error(404, *NOT_FOUND)

    if key == ("item", "PUT"):
        item = store.update(user, req.app_id, clean_application(_json_body(req)))
        return Response(200, to_public(item)) if item else _error(404, *NOT_FOUND)

    if key == ("item", "DELETE"):
        if store.delete(user, req.app_id) is None:
            return _error(404, *NOT_FOUND)
        files.delete_all(user, req.app_id)
        return Response(204)

    if key == ("cv", "POST"):
        return _upload_cv(req, deps, user)

    if key == ("cv_link", "GET"):
        item = store.get(user, req.app_id)
        cv = (item or {}).get("cv")
        if not cv or cv.get("status") == "rejected":
            return _error(404, "No CV for this application.")
        url = files.download_link(cv["key"], cv.get("originalName", "cv.pdf"))
        return Response(200, {"url": url, "expiresIn": LINK_SECONDS})

    return _error(405, "Method not allowed.")


def _upload_cv(req: Request, deps: Deps, user: str) -> Response:
    data = req.body or b""
    if len(data) > MAX_CV_BYTES:
        return _error(413, "CV must be at most 5 MB.")
    if not data.startswith(b"%PDF"):
        return _error(400, "The file is not a PDF.")

    from store import _now  # same timestamp format as the rest of the record

    key = deps.files.new_key(user, req.app_id)
    cv = {"key": key, "status": "pending", "originalName": _file_name(req), "uploadedAt": _now()}
    # Record first, then upload: the Lambda only writes its result if the record points at this key.
    result = deps.store.set_cv(user, req.app_id, cv)
    if result is None:
        return _error(404, *NOT_FOUND)
    item, previous = result

    deps.files.put(key, data)
    if previous and previous.get("key") and previous["key"] != key:
        deps.files.delete(previous["key"])
    return Response(202, to_public(item))
