import os
from pathlib import Path
from uuid import UUID, uuid4

import psycopg
import pytest
from dotenv import dotenv_values

pytestmark = pytest.mark.api


@pytest.fixture
def database():
    local_config = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    dsn = os.environ.get("QA_DATABASE_URL") or os.environ.get("DATABASE_URL")
    dsn = dsn or local_config.get("DATABASE_URL")
    assert dsn, "Set QA_DATABASE_URL or configure DATABASE_URL in .env"
    with psycopg.connect(
        dsn.replace("postgresql+psycopg://", "postgresql://", 1),
        autocommit=True,
        options="-c default_transaction_read_only=on",
    ) as connection:
        yield connection


def test_login_token_identifies_registered_account(api, account):
    response = api.post("login/test-token", headers=account.headers)
    assert response.status_code == 200
    identity = response.json()
    assert identity["id"] == account.id
    assert identity["email"] == account.email
    assert identity["is_superuser"] is False


def test_wrong_password_is_rejected(api, account):
    response = api.post(
        "login/access-token",
        data={"username": account.email, "password": "different-password"},
    )
    assert response.status_code == 400
    assert response.json() == {"detail": "Incorrect email or password"}


def test_anonymous_user_cannot_list_items(api):
    response = api.get("items/")
    assert response.status_code == 401
    assert response.headers["www-authenticate"].lower() == "bearer"


def test_item_lifecycle_is_persisted_in_postgresql(api, account, database):
    created = api.post(
        "items/", headers=account.headers, json={"title": "Original", "description": "QA"}
    )
    assert created.status_code == 200
    item = created.json()
    item_id = UUID(item["id"])
    assert item["owner_id"] == account.id
    item_path = f"items/{item_id}"
    query = "SELECT title, owner_id FROM item WHERE id = %s"
    assert database.execute(query, (item_id,)).fetchone() == ("Original", UUID(account.id))

    updated = api.put(item_path, headers=account.headers, json={"title": "Updated"})
    assert updated.status_code == 200
    assert updated.json()["description"] == "QA"
    assert database.execute(query, (item_id,)).fetchone() == ("Updated", UUID(account.id))

    deleted = api.delete(item_path, headers=account.headers)
    assert deleted.status_code == 200
    assert database.execute(query, (item_id,)).fetchone() is None
    assert api.get(item_path, headers=account.headers).status_code == 404


@pytest.mark.parametrize("payload", [{}, {"title": ""}, {"title": "x" * 256}])
def test_invalid_item_title_is_rejected(api, account, payload):
    response = api.post("items/", headers=account.headers, json=payload)
    assert response.status_code == 422
    assert any(error["loc"] == ["body", "title"] for error in response.json()["detail"])
    listing = api.get("items/", headers=account.headers)
    assert listing.status_code == 200
    assert listing.json() == {"data": [], "count": 0}


def test_items_are_isolated_between_accounts(api, account_factory):
    owner = account_factory()
    other = account_factory()
    created = api.post("items/", headers=owner.headers, json={"title": "Private item"})
    assert created.status_code == 200
    item_path = f"items/{created.json()['id']}"

    listing = api.get("items/", headers=other.headers)
    assert listing.status_code == 200
    assert listing.json() == {"data": [], "count": 0}
    assert api.get(item_path, headers=other.headers).status_code == 403
    assert api.put(item_path, headers=other.headers, json={"title": "Wrong owner"}).status_code == 403
    assert api.delete(item_path, headers=other.headers).status_code == 403

    owned = api.get(item_path, headers=owner.headers)
    assert owned.status_code == 200
    assert owned.json()["title"] == "Private item"


def test_unknown_item_returns_not_found(api, account):
    response = api.get(f"items/{uuid4()}", headers=account.headers)
    assert response.status_code == 404
    assert response.json() == {"detail": "Item not found"}
