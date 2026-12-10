"""DynamoDB access. Every query is keyed by the caller's userId, so users only see their own data."""

import uuid
from datetime import datetime, timezone

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def _missing(err: ClientError) -> bool:
    return err.response["Error"]["Code"] == "ConditionalCheckFailedException"


class ApplicationStore:
    def __init__(self, table):
        self.table = table

    def list(self, user_id: str) -> list[dict]:
        items, kwargs = [], {"KeyConditionExpression": Key("userId").eq(user_id)}
        while True:
            page = self.table.query(**kwargs)
            items += page["Items"]
            if "LastEvaluatedKey" not in page:
                return items
            kwargs["ExclusiveStartKey"] = page["LastEvaluatedKey"]

    def get(self, user_id: str, app_id: str) -> dict | None:
        return self.table.get_item(Key={"userId": user_id, "applicationId": app_id}).get("Item")

    def create(self, user_id: str, fields: dict) -> dict:
        now = _now()
        item = {
            **fields,
            "userId": user_id,
            "applicationId": str(uuid.uuid4()),
            "createdAt": now,
            "updatedAt": now,
        }
        self.table.put_item(Item=item, ConditionExpression="attribute_not_exists(applicationId)")
        return item

    def update(self, user_id: str, app_id: str, fields: dict) -> dict | None:
        names = {f"#{k}": k for k in fields} | {"#updatedAt": "updatedAt"}
        values = {f":{k}": v for k, v in fields.items()} | {":updatedAt": _now()}
        try:
            return self.table.update_item(
                Key={"userId": user_id, "applicationId": app_id},
                UpdateExpression="SET " + ", ".join(f"#{k} = :{k}" for k in [*fields, "updatedAt"]),
                ConditionExpression="attribute_exists(applicationId)",
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
                ReturnValues="ALL_NEW",
            )["Attributes"]
        except ClientError as err:
            if _missing(err):
                return None
            raise

    def delete(self, user_id: str, app_id: str) -> dict | None:
        return self.table.delete_item(
            Key={"userId": user_id, "applicationId": app_id}, ReturnValues="ALL_OLD"
        ).get("Attributes")

    def set_cv(self, user_id: str, app_id: str, cv: dict) -> tuple[dict, dict | None] | None:
        """Point the record at a new CV. Returns (new item, previous cv) or None if missing."""
        try:
            resp = self.table.update_item(
                Key={"userId": user_id, "applicationId": app_id},
                UpdateExpression="SET cv = :cv, updatedAt = :now",
                ConditionExpression="attribute_exists(applicationId)",
                ExpressionAttributeValues={":cv": cv, ":now": _now()},
                ReturnValues="ALL_OLD",
            )
        except ClientError as err:
            if _missing(err):
                return None
            raise
        old = resp["Attributes"]
        new = {**old, "cv": cv}
        return new, old.get("cv")
