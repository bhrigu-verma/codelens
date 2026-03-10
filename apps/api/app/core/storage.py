"""MinIO storage client for repository files and artifacts."""

import io
from pathlib import Path

import structlog
from minio import Minio
from minio.error import MinioException, S3Error

from app.config import get_settings
from app.core.exceptions import StorageError

logger = structlog.get_logger(__name__)

_client: Minio | None = None


def get_storage() -> Minio:
    """Get the MinIO client singleton."""
    global _client
    if _client is None:
        settings = get_settings()
        _client = Minio(
            endpoint=settings.minio_endpoint,
            access_key=settings.minio_access_key,
            secret_key=settings.minio_secret_key,
            secure=settings.minio_secure,
        )
    return _client


async def ensure_bucket_exists(bucket: str | None = None) -> None:
    """Create the bucket if it doesn't exist."""
    settings = get_settings()
    bucket = bucket or settings.minio_bucket
    client = get_storage()
    try:
        if not client.bucket_exists(bucket):
            client.make_bucket(bucket)
            logger.info("minio_bucket_created", bucket=bucket)
    except (MinioException, Exception) as e:
        logger.error("minio_bucket_ensure_failed", bucket=bucket, error=str(e))
        raise StorageError(f"Failed to create bucket: {e}") from e


def _object_key(org_id: str, repo_id: str, path: str) -> str:
    """Build a namespaced object key."""
    return f"orgs/{org_id}/repos/{repo_id}/{path.lstrip('/')}"


def upload_bytes(
    data: bytes,
    org_id: str,
    repo_id: str,
    path: str,
    content_type: str = "application/octet-stream",
    bucket: str | None = None,
) -> str:
    """Upload bytes to MinIO and return the object key."""
    settings = get_settings()
    bucket = bucket or settings.minio_bucket
    key = _object_key(org_id, repo_id, path)
    client = get_storage()
    try:
        client.put_object(
            bucket_name=bucket,
            object_name=key,
            data=io.BytesIO(data),
            length=len(data),
            content_type=content_type,
        )
        return key
    except (MinioException, Exception) as e:
        logger.error("minio_upload_failed", key=key, error=str(e))
        raise StorageError(f"Upload failed: {e}") from e


def download_bytes(
    org_id: str,
    repo_id: str,
    path: str,
    bucket: str | None = None,
) -> bytes:
    """Download an object from MinIO and return its bytes."""
    settings = get_settings()
    bucket = bucket or settings.minio_bucket
    key = _object_key(org_id, repo_id, path)
    client = get_storage()
    try:
        response = client.get_object(bucket_name=bucket, object_name=key)
        return response.read()
    except S3Error as e:
        if e.code == "NoSuchKey":
            raise StorageError(f"Object not found: {key}") from e
        raise StorageError(f"Download failed: {e}") from e
    finally:
        try:
            response.close()
            response.release_conn()
        except Exception:
            pass


def delete_object(
    org_id: str,
    repo_id: str,
    path: str,
    bucket: str | None = None,
) -> None:
    """Delete an object from MinIO."""
    settings = get_settings()
    bucket = bucket or settings.minio_bucket
    key = _object_key(org_id, repo_id, path)
    client = get_storage()
    try:
        client.remove_object(bucket_name=bucket, object_name=key)
    except (MinioException, Exception) as e:
        logger.error("minio_delete_failed", key=key, error=str(e))
        raise StorageError(f"Delete failed: {e}") from e


def delete_repo_objects(
    org_id: str,
    repo_id: str,
    bucket: str | None = None,
) -> int:
    """Delete all objects for a repository. Returns count deleted."""
    settings = get_settings()
    bucket = bucket or settings.minio_bucket
    prefix = f"orgs/{org_id}/repos/{repo_id}/"
    client = get_storage()
    try:
        objects = client.list_objects(bucket_name=bucket, prefix=prefix, recursive=True)
        keys = [obj.object_name for obj in objects]
        for key in keys:
            client.remove_object(bucket_name=bucket, object_name=key)
        return len(keys)
    except (MinioException, Exception) as e:
        logger.error("minio_delete_repo_failed", prefix=prefix, error=str(e))
        raise StorageError(f"Repo delete failed: {e}") from e


def get_presigned_url(
    org_id: str,
    repo_id: str,
    path: str,
    expires_seconds: int = 3600,
    bucket: str | None = None,
) -> str:
    """Generate a presigned download URL."""
    from datetime import timedelta
    settings = get_settings()
    bucket = bucket or settings.minio_bucket
    key = _object_key(org_id, repo_id, path)
    client = get_storage()
    try:
        return client.presigned_get_object(
            bucket_name=bucket,
            object_name=key,
            expires=timedelta(seconds=expires_seconds),
        )
    except (MinioException, Exception) as e:
        raise StorageError(f"Presigned URL generation failed: {e}") from e
