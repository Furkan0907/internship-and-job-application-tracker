"""CV files in the private S3 bucket. Keys never contain the user's file name."""

import uuid

import boto3
from botocore.config import Config

MAX_CV_BYTES = 5 * 1024 * 1024
LINK_SECONDS = 60


def make_s3_client(region: str):
    """S3 client pinned to the regional endpoint, which presigned links need."""
    return boto3.client(
        "s3",
        region_name=region,
        endpoint_url=f"https://s3.{region}.amazonaws.com",
        config=Config(signature_version="s3v4", s3={"addressing_style": "virtual"}),
    )


class CvFiles:
    def __init__(self, s3, bucket: str):
        self.s3 = s3
        self.bucket = bucket

    @staticmethod
    def prefix(user_id: str, app_id: str) -> str:
        return f"cv/{user_id}/{app_id}/"

    def new_key(self, user_id: str, app_id: str) -> str:
        return f"{self.prefix(user_id, app_id)}{uuid.uuid4()}.pdf"

    def put(self, key: str, data: bytes) -> None:
        # Creating the object fires the S3 event that runs the ATS Lambda.
        self.s3.put_object(Bucket=self.bucket, Key=key, Body=data, ContentType="application/pdf")

    def delete(self, key: str) -> None:
        self.s3.delete_object(Bucket=self.bucket, Key=key)

    def delete_all(self, user_id: str, app_id: str) -> None:
        paginator = self.s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=self.bucket, Prefix=self.prefix(user_id, app_id)):
            for obj in page.get("Contents", []):
                self.delete(obj["Key"])

    def download_link(self, key: str, file_name: str) -> str:
        safe_name = file_name.replace('"', "")
        return self.s3.generate_presigned_url(
            "get_object",
            Params={
                "Bucket": self.bucket,
                "Key": key,
                "ResponseContentType": "application/pdf",
                "ResponseContentDisposition": f'inline; filename="{safe_name}"',
            },
            ExpiresIn=LINK_SECONDS,
        )
