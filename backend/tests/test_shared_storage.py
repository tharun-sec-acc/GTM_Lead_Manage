from io import BytesIO
from unittest.mock import MagicMock

import pytest

from app.storage import LocalStorageAdapter, SharedStorage, StorageError, new_storage_key


def test_tenant_object_keys_and_legacy_reads(tmp_path, monkeypatch):
    local = LocalStorageAdapter(tmp_path)
    local.store("att_old.pdf", b"legacy")
    monkeypatch.setenv("ATTACHMENT_S3_BUCKET", "private")
    client = MagicMock()
    adapter = SharedStorage(local, "private", client)
    keys = [new_storage_key(org) for org in ("a", "b")]
    for key in keys:
        adapter.store(key, b"content")
    paths = [call.kwargs["Key"] for call in client.put_object.call_args_list]
    assert paths[0].split("/")[1] != paths[1].split("/")[1]
    assert client.put_object.call_args.kwargs["ServerSideEncryption"] == "AES256"
    assert adapter.retrieve("att_old.pdf") == b"legacy"
    client.get_object.return_value = {"Body": BytesIO(b"content")}
    assert adapter.retrieve(keys[0]) == b"content"
    assert client.get_object.call_args.kwargs["Key"] == paths[0]
    adapter.delete(keys[0])
    assert client.delete_object.call_args.kwargs["Key"] == paths[0]
    for key in ("../att_old.pdf", "..", "s3_bad"):
        with pytest.raises(StorageError):
            adapter.retrieve(key)


@pytest.mark.parametrize("extension", [".pdf", ".docx", ".xlsx", ".png", ".gif", ".webp"])
def test_reject_disguised_document(extension):
    from fastapi import HTTPException
    from app.document_validation import validate_document

    with pytest.raises(HTTPException) as exc:
        validate_document(extension, b"not a document")
    assert exc.value.status_code == 422
