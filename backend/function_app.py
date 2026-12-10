"""Azure Functions (Python v2 model) entry point. Thin adapter around api.handle()."""

import json
import os

import azure.functions as func

import api

app = func.FunctionApp(http_auth_level=func.AuthLevel.ANONYMOUS)

_deps = None


def get_deps() -> api.Deps:
    """Build clients once per instance. AWS keys arrive as environment variables
    (AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY) resolved from Key Vault references."""
    global _deps
    if _deps is None:
        import boto3

        from auth import TokenValidator
        from files import CvFiles, make_s3_client
        from store import ApplicationStore

        region = os.environ["AWS_REGION"]
        table = boto3.resource("dynamodb", region_name=region).Table(os.environ["TABLE_NAME"])
        _deps = api.Deps(
            validator=TokenValidator(os.environ["ENTRA_TENANT_ID"], os.environ["ENTRA_CLIENT_ID"]),
            store=ApplicationStore(table),
            files=CvFiles(make_s3_client(region), os.environ["BUCKET_NAME"]),
        )
    return _deps


def _run(req: func.HttpRequest, route: str) -> func.HttpResponse:
    request = api.Request(
        method=req.method.upper(),
        route=route,
        app_id=req.route_params.get("id"),
        headers={k.lower(): v for k, v in req.headers.items()},
        body=req.get_body(),
    )
    res = api.handle(request, get_deps())
    body = None if res.body is None else json.dumps(res.body)
    return func.HttpResponse(
        body, status_code=res.status, headers=res.headers, mimetype="application/json"
    )


@app.route(route="health", methods=["GET"])
def health(req: func.HttpRequest) -> func.HttpResponse:
    return func.HttpResponse(json.dumps({"status": "ok"}), mimetype="application/json")


@app.route(route="applications", methods=["GET", "POST"])
def applications(req: func.HttpRequest) -> func.HttpResponse:
    return _run(req, "list")


@app.route(route="applications/{id}", methods=["GET", "PUT", "DELETE"])
def application(req: func.HttpRequest) -> func.HttpResponse:
    return _run(req, "item")


@app.route(route="applications/{id}/cv", methods=["POST"])
def application_cv(req: func.HttpRequest) -> func.HttpResponse:
    return _run(req, "cv")


@app.route(route="applications/{id}/cv/link", methods=["GET"])
def application_cv_link(req: func.HttpRequest) -> func.HttpResponse:
    return _run(req, "cv_link")
