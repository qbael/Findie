"""Private R2 processed-image storage; accepts no original-image keys."""

import asyncio
from hashlib import sha256
from backend.app.shared.errors import ApiError


def secret(value):
    return value.get_secret_value() if hasattr(value, "get_secret_value") else value


class ProcessedStorage:
    def __init__(self, settings):
        self.settings = settings
        self.bucket = settings.r2_bucket_name
        self.endpoint = settings.r2_endpoint or (
            f"https://{settings.r2_account_id}.r2.cloudflarestorage.com"
            if settings.r2_account_id
            else ""
        )
        self.configured = bool(
            self.endpoint
            and self.bucket
            and secret(settings.r2_access_key_id)
            and secret(settings.r2_secret_access_key)
        )
        self._client = None

    @property
    def client(self):
        if not self.configured:
            raise ApiError(503, "Processed image storage is not configured.")
        if self._client is None:
            import boto3
            from botocore.config import Config

            self._client = boto3.client(
                "s3",
                endpoint_url=self.endpoint,
                aws_access_key_id=secret(self.settings.r2_access_key_id),
                aws_secret_access_key=secret(self.settings.r2_secret_access_key),
                region_name="auto",
                config=Config(
                    connect_timeout=5, read_timeout=30, retries={"max_attempts": 2}
                ),
            )
        return self._client

    async def put(self, record, body):
        if record.object_kind != "processed" or not record.object_key.startswith(
            "processed/"
        ):
            raise ApiError(400, "Only processed images may be stored.")
        if sha256(body).hexdigest() != record.sha256 or len(body) != record.byte_size:
            raise ApiError(400, "Processed output failed integrity verification.")
        try:
            await asyncio.to_thread(
                self.client.put_object,
                Bucket=record.bucket,
                Key=record.object_key,
                Body=body,
                ContentType=record.content_type,
            )
        except ApiError:
            raise
        except Exception:
            raise ApiError(503, "Processed image storage is unavailable.") from None

    async def read(self, record):
        def read():
            result = self.client.get_object(Bucket=record.bucket, Key=record.object_key)
            with result["Body"] as stream:
                return stream.read(10 * 1024 * 1024 + 1)

        try:
            body = await asyncio.to_thread(read)
        except ApiError:
            raise
        except Exception:
            raise ApiError(503, "Processed image storage is unavailable.") from None
        if len(body) != record.byte_size or sha256(body).hexdigest() != record.sha256:
            raise ApiError(503, "The stored output failed integrity verification.")
        return body

    async def delete(self, record):
        if record.object_kind != "processed" or not record.object_key.startswith(
            "processed/"
        ):
            raise ApiError(400, "Invalid processed object key.")
        await asyncio.to_thread(
            self.client.delete_object, Bucket=record.bucket, Key=record.object_key
        )
