from __future__ import annotations

import asyncio
import io

from minio import Minio
from minio.error import S3Error


class MinioStore:
    def __init__(self, endpoint: str, access_key: str, secret_key: str, bucket: str, secure: bool = False):
        self._client = Minio(endpoint, access_key=access_key, secret_key=secret_key, secure=secure)
        self._bucket = bucket

    async def ensure_ready(self) -> None:
        await asyncio.to_thread(self._make_bucket)

    async def put(self, key: str, data: bytes) -> None:
        stream = io.BytesIO(data)
        await asyncio.to_thread(
            self._client.put_object, self._bucket, key, stream, len(data), "application/octet-stream"
        )

    async def get(self, key: str) -> bytes:
        return await asyncio.to_thread(self._read_object, key)

    async def delete(self, key: str) -> None:
        await asyncio.to_thread(self._remove_object, key)

    def _make_bucket(self) -> None:
        if self._client.bucket_exists(self._bucket):
            return
        try:
            self._client.make_bucket(self._bucket)
        except S3Error as error:
            if error.code != "BucketAlreadyOwnedByYou":    # another API process was faster
                raise

    def _read_object(self, key: str) -> bytes:
        response = self._client.get_object(self._bucket, key)
        try:
            return response.read()
        finally:
            response.close()
            response.release_conn()

    def _remove_object(self, key: str) -> None:
        try:
            self._client.remove_object(self._bucket, key)
        except S3Error:
            pass    # already gone
