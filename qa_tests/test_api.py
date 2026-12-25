from uuid import UUID, uuid4

import allure
import pytest

pytestmark = pytest.mark.api


@allure.feature("API 与数据库回归")
@allure.story("认证与权限")
def test_login_token_identifies_registered_account(api, account):
    response = api.post("login/test-token", headers=account.headers)
    assert response.status_code == 200
    identity = response.json()
    assert identity["id"] == account.id
    assert identity["email"] == account.email
    assert identity["is_superuser"] is False


@allure.feature("API 与数据库回归")
@allure.story("认证与权限")
def test_wrong_password_is_rejected(api, account):
    response = api.post(
        "login/access-token",
        data={"username": account.email, "password": "different-password"},
    )
    assert response.status_code == 400
    assert response.json() == {"detail": "Incorrect email or password"}


@allure.feature("API 与数据库回归")
@allure.story("认证与权限")
def test_anonymous_user_cannot_list_items(api):
    response = api.get("items/")
    assert response.status_code == 401
    assert response.headers["www-authenticate"].lower() == "bearer"


@allure.feature("API 与数据库回归")
@allure.story("条目持久化")
def test_item_lifecycle_is_persisted_in_postgresql(api, account, database):
    created = api.post(
        "items/",
        headers=account.headers,
        json={"title": "Original", "description": "QA"},
    )
    assert created.status_code == 200
    item = created.json()
    item_id = UUID(item["id"])
    assert item["owner_id"] == account.id
    item_path = f"items/{item_id}"
    query = "SELECT title, owner_id FROM item WHERE id = %s"
    assert database.execute(query, (item_id,)).fetchone() == (
        "Original",
        UUID(account.id),
    )

    read = api.get(item_path, headers=account.headers)
    assert read.status_code == 200
    assert read.json() == item

    updated = api.put(item_path, headers=account.headers, json={"title": "Updated"})
    assert updated.status_code == 200
    assert updated.json()["description"] == "QA"
    assert database.execute(query, (item_id,)).fetchone() == (
        "Updated",
        UUID(account.id),
    )

    deleted = api.delete(item_path, headers=account.headers)
    assert deleted.status_code == 200
    assert database.execute(query, (item_id,)).fetchone() is None
    assert api.get(item_path, headers=account.headers).status_code == 404


@pytest.mark.parametrize("payload", [{}, {"title": ""}], ids=["missing", "empty"])
@allure.feature("API 与数据库回归")
@allure.story("输入校验")
def test_invalid_item_title_is_rejected(api, account, payload):
    response = api.post("items/", headers=account.headers, json=payload)
    assert response.status_code == 422
    assert any(error["loc"] == ["body", "title"] for error in response.json()["detail"])
    listing = api.get("items/", headers=account.headers)
    assert listing.status_code == 200
    assert listing.json() == {"data": [], "count": 0}


@pytest.mark.parametrize("method", ["POST", "PUT"], ids=["create", "update"])
@pytest.mark.parametrize("field", ["title", "description"])
@pytest.mark.parametrize("length", [255, 256], ids=["max", "over-max"])
@allure.feature("API 与数据库回归")
@allure.story("输入校验")
def test_item_field_length_boundary(
    api, account, create_item, database, method, field, length
):
    initial = {"title": "Original", "description": "Original description"}
    proposed = initial | {field: "x" * length}
    if method == "POST":
        response = api.post("items/", headers=account.headers, json=proposed)
        unchanged_rows = []
    else:
        item = create_item(account, **initial)
        response = api.put(
            f"items/{item['id']}",
            headers=account.headers,
            json={field: proposed[field]},
        )
        unchanged_rows = [(initial["title"], initial["description"])]

    rows = database.execute(
        "SELECT title, description FROM item WHERE owner_id = %s", (UUID(account.id),)
    ).fetchall()
    if length == 255:
        assert response.status_code == 200
        saved = response.json()
        assert saved["title"] == proposed["title"]
        assert saved["description"] == proposed["description"]
        assert rows == [(proposed["title"], proposed["description"])]
    else:
        assert response.status_code == 422
        assert any(
            error["loc"] == ["body", field] and error["type"] == "string_too_long"
            for error in response.json()["detail"]
        )
        assert rows == unchanged_rows


@pytest.mark.parametrize(
    ("skip", "limit", "expected_size"),
    [(0, 2, 2), (1, 2, 2), (2, 2, 1), (4, 2, 0)],
    ids=["first-page", "offset-page", "partial-last-page", "out-of-range"],
)
@allure.feature("API 与数据库回归")
@allure.story("分页与数据隔离")
def test_item_pagination_uses_owner_total_and_offset(
    api, account_factory, create_item, database, skip, limit, expected_size
):
    owner = account_factory()
    other = account_factory()
    for title in ("First item", "Second item", "Third item"):
        create_item(owner, title=title)
    create_item(other, title="Other account's item")

    database_ids = [
        str(item_id)
        for (item_id,) in database.execute(
            "SELECT id FROM item WHERE owner_id = %s ORDER BY created_at DESC",
            (UUID(owner.id),),
        )
    ]
    assert len(database_ids) == 3
    response = api.get(
        "items/", headers=owner.headers, params={"skip": skip, "limit": limit}
    )
    assert response.status_code == 200
    page = response.json()
    assert page["count"] == len(database_ids)
    assert len(page["data"]) == expected_size
    assert [item["id"] for item in page["data"]] == database_ids[skip : skip + limit]
    assert all(item["owner_id"] == owner.id for item in page["data"])


@allure.feature("API 与数据库回归")
@allure.story("分页与数据隔离")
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
    assert (
        api.put(
            item_path, headers=other.headers, json={"title": "Wrong owner"}
        ).status_code
        == 403
    )
    assert api.delete(item_path, headers=other.headers).status_code == 403

    owned = api.get(item_path, headers=owner.headers)
    assert owned.status_code == 200
    assert owned.json()["title"] == "Private item"


@allure.feature("API 与数据库回归")
@allure.story("条目持久化")
def test_unknown_item_returns_not_found(api, account):
    response = api.get(f"items/{uuid4()}", headers=account.headers)
    assert response.status_code == 404
    assert response.json() == {"detail": "Item not found"}
