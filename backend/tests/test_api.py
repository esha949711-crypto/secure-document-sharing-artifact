import json

import pytest
from fastapi.testclient import TestClient

import main


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "API_TOKEN", "test-secret-token")
    monkeypatch.setattr(main, "DB_PATH", tmp_path / "secureshare-test.db")
    with TestClient(main.app) as test_client:
        yield test_client


def sample_package():
    return {
        "format": "SDSP",
        "version": 1,
        "header": json.dumps(
            {"name": "sample.txt", "mime": "text/plain", "size": 5},
            separators=(",", ":"),
        ),
        "nonce": "dGVzdG5vbmNl",
        "ciphertext": "ZW5jcnlwdGVk",
        "tag": "dGVzdHRhZw==",
        "wrappedKey": "d3JhcHBlZGtleQ==",
    }


def test_health_endpoint_is_public(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_upload_requires_bearer_token(client):
    response = client.post("/api/packages", json={"package": sample_package()})
    assert response.status_code == 401


def test_upload_retrieve_and_authenticated_listing(client):
    package = sample_package()
    headers = {"Authorization": "Bearer test-secret-token"}

    upload = client.post(
        "/api/packages",
        json={"package": package},
        headers=headers,
    )
    assert upload.status_code == 201
    reference = upload.json()["id"]
    assert len(reference) == 32

    retrieved = client.get(f"/api/packages/{reference}")
    assert retrieved.status_code == 200
    assert retrieved.json()["package"] == package

    listing = client.get("/api/packages", headers=headers)
    assert listing.status_code == 200
    assert listing.json()["items"][0]["id"] == reference


def test_upload_rejects_unsupported_package(client):
    package = sample_package()
    package["format"] = "NOT-SDSP"
    response = client.post(
        "/api/packages",
        json={"package": package},
        headers={"Authorization": "Bearer test-secret-token"},
    )
    assert response.status_code == 422


def test_retrieval_does_not_reveal_unknown_reference(client):
    response = client.get("/api/packages/" + "0" * 32)
    assert response.status_code == 404
