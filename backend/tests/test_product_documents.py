"""Product documents: upload, text extraction, knowledge composition, delete."""

import io

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.database import Base, get_db
from app.main import app
from app.models import Product
from app.products import build_product_knowledge
from app.storage import StorageAdapter, StorageKeyNotFound
from app import storage as storage_module


class InMemoryStorage(StorageAdapter):
    def __init__(self):
        self.data: dict[str, bytes] = {}

    def store(self, key: str, data: bytes) -> str:
        self.data[key] = data
        return key

    def retrieve(self, key: str) -> bytes:
        if key not in self.data:
            raise StorageKeyNotFound(key)
        return self.data[key]

    def delete(self, key: str) -> None:
        self.data.pop(key, None)


@pytest.fixture
def db(tmp_path):
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, expire_on_commit=False)
    store = InMemoryStorage()
    storage_module.set_storage(store)

    def override_db():
        with factory() as session:
            yield session

    def override_storage():
        return store

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[storage_module.get_storage] = override_storage
    with TestClient(app) as client:
        yield client, factory, store
    app.dependency_overrides.clear()
    storage_module.set_storage(None)
    engine.dispose()


def make_product(client, name="Doc Product"):
    response = client.post(
        "/products", json={"name": name, "slug": name.lower().replace(" ", "-")}
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_upload_extracts_text_and_feeds_product_knowledge(db):
    client, factory, store = db
    product_id = make_product(client)
    content = b"DocuFlow inspects vehicle damage with computer vision.\n"

    response = client.post(
        f"/products/{product_id}/documents",
        files={"file": ("overview.txt", io.BytesIO(content), "text/plain")},
    )

    assert response.status_code == 201, response.text
    document = response.json()
    assert document["filename"] == "overview.txt"
    assert document["has_extracted_text"] is True
    assert any(value == content for value in store.data.values())

    with factory() as session:
        product = session.get(Product, product_id)
        knowledge = build_product_knowledge(session, product)
    assert "DocuFlow inspects vehicle damage" in knowledge


def test_rejects_unsupported_extension(db):
    client, _, _ = db
    product_id = make_product(client)

    response = client.post(
        f"/products/{product_id}/documents",
        files={"file": ("run.exe", io.BytesIO(b"MZ"), "application/octet-stream")},
    )

    assert response.status_code == 422


def test_list_and_delete_removes_file(db):
    client, _, store = db
    product_id = make_product(client)
    upload = client.post(
        f"/products/{product_id}/documents",
        files={"file": ("notes.md", io.BytesIO(b"# Notes"), "text/markdown")},
    )
    document_id = upload.json()["id"]

    listed = client.get(f"/products/{product_id}/documents")
    assert listed.status_code == 200
    assert [item["id"] for item in listed.json()] == [document_id]

    deleted = client.delete(f"/products/{product_id}/documents/{document_id}")
    assert deleted.status_code == 200
    assert client.get(f"/products/{product_id}/documents").json() == []
    assert store.data == {}
