"""Storage adapter interface and local Docker-volume implementation."""

import hashlib
import os
import re
from uuid import uuid4
import tempfile
from abc import ABC, abstractmethod
from pathlib import Path


class StorageError(Exception):
    pass


class StorageKeyNotFound(StorageError):
    pass


class StorageQuotaExceeded(StorageError):
    pass


class StorageAdapter(ABC):
    @abstractmethod
    def store(self, key: str, data: bytes) -> str:
        """Persist data and return the storage key."""

    @abstractmethod
    def retrieve(self, key: str) -> bytes:
        """Return data for key; raise StorageKeyNotFound if missing."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """Delete data for key; succeed silently if already absent."""


class LocalStorageAdapter(StorageAdapter):
    """Stores files on the local filesystem under base_dir."""

    def __init__(self, base_dir: str | None = None):
        if base_dir is None:
            base_dir = os.environ.get("ATTACHMENT_STORAGE_DIR", "/app/attachments")
            try:
                Path(base_dir).mkdir(parents=True, exist_ok=True)
            except (PermissionError, OSError):
                base_dir = str(Path(__file__).resolve().parent.parent / "attachments")
        self._base = Path(base_dir)
        self._base.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        # Sanitise key: allow only alphanumeric, dash, underscore, dot
        safe = "".join(c for c in key if c.isalnum() or c in "-_.")
        if not safe or safe != key or safe in {".", ".."} or (self._base / safe).is_symlink():
            raise StorageError(f"Invalid storage key: {key!r}")
        return self._base / safe

    def store(self, key: str, data: bytes) -> str:
        path = self._path(key)
        try:
            # Atomic write via temp file in the same directory
            fd, tmp = tempfile.mkstemp(dir=self._base)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(data)
                os.replace(tmp, path)
            except Exception:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise
        except OSError as exc:
            if exc.errno == 28:  # ENOSPC
                raise StorageQuotaExceeded("Attachment storage is full.") from exc
            raise StorageError(f"Failed to write attachment: {exc}") from exc
        return key

    def retrieve(self, key: str) -> bytes:
        path = self._path(key)
        if not path.exists():
            raise StorageKeyNotFound(f"Attachment key {key!r} not found.")
        return path.read_bytes()

    def delete(self, key: str) -> None:
        path = self._path(key)
        try:
            path.unlink()
        except FileNotFoundError:
            pass  # idempotent
        except OSError as exc:
            raise StorageError(f"Failed to delete attachment: {exc}") from exc


# Singleton default adapter — override in tests
_default_adapter: StorageAdapter | None = None


def get_storage() -> StorageAdapter:
    global _default_adapter
    if _default_adapter is None:
        local = LocalStorageAdapter()
        bucket = os.environ.get("ATTACHMENT_S3_BUCKET")
        _default_adapter = SharedStorage(local, bucket) if bucket else local
    return _default_adapter


def set_storage(adapter: StorageAdapter) -> None:
    global _default_adapter
    _default_adapter = adapter
def new_storage_key(org_id: str) -> str:
    if not org_id:
        raise StorageError("An owner is required")
    tenant = hashlib.sha256(org_id.encode()).hexdigest()
    scheme = "s3" if os.environ.get("ATTACHMENT_S3_BUCKET") else "local"
    return f"{scheme}_{tenant}_{uuid4().hex}"


class SharedStorage(StorageAdapter):
    """Route newly issued S3 keys to private objects and preserve old local references."""
    def __init__(self, local, bucket, client=None):
        if client is None:
            import boto3
            from botocore.config import Config
            client = boto3.client("s3", endpoint_url=os.environ.get("ATTACHMENT_S3_ENDPOINT") or None,
                                  config=Config(connect_timeout=3, read_timeout=20,
                                                retries={"total_max_attempts": 3}))
        self.local, self.bucket, self.client = local, bucket, client

    def _object(self, key):
        match = re.fullmatch(r"s3_([0-9a-f]{64})_([0-9a-f]{32})", key)
        if not match:
            raise StorageError("Invalid object key")
        return {"Bucket": self.bucket, "Key": f"tenants/{match[1]}/documents/{match[2]}"}

    def store(self, key, data):
        if not key.startswith("s3_"):
            return self.local.store(key, data)
        try:
            self.client.put_object(**self._object(key), Body=data, ServerSideEncryption="AES256")
        except Exception as exc:
            raise StorageError("Object write failed") from exc
        return key

    def retrieve(self, key):
        if not key.startswith("s3_"):
            return self.local.retrieve(key)
        try:
            stream = self.client.get_object(**self._object(key))["Body"]
            try:
                data = stream.read(10 * 1024 * 1024 + 1)
                if len(data) > 10 * 1024 * 1024:
                    raise StorageError("Object exceeds download limit")
                return data
            finally:
                stream.close()
        except Exception as exc:
            if getattr(exc, "response", {}).get("Error", {}).get("Code") in ("NoSuchKey", "404"):
                raise StorageKeyNotFound("Document unavailable") from exc
            raise StorageError("Object read failed") from exc

    def delete(self, key):
        if not key.startswith("s3_"):
            return self.local.delete(key)
        try:
            self.client.delete_object(**self._object(key))
        except Exception as exc:
            raise StorageError("Object deletion failed") from exc
