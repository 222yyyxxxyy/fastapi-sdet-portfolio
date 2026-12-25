import re
from uuid import UUID

import allure
import pytest
from playwright.sync_api import Locator, Page, expect

pytestmark = pytest.mark.ui


def item_row(page: Page, item_id: str) -> Locator:
    return page.get_by_role("row").filter(has=page.get_by_text(item_id, exact=True))


def save_item(page: Page, title: str, description: str) -> None:
    dialog = page.get_by_role("dialog")
    dialog.get_by_label("Title").fill(title)
    dialog.get_by_label("Description").fill(description)
    dialog.get_by_role("button", name="Save", exact=True).click()
    expect(dialog).to_be_hidden()


def expect_persisted_item(page, api, database, account, item_id, title, description):
    row = item_row(page, item_id)
    expect(row.get_by_role("cell", name=title, exact=True)).to_be_visible()
    expect(row.get_by_role("cell", name=description, exact=True)).to_be_visible()

    response = api.get(f"items/{item_id}", headers=account.headers)
    assert response.status_code == 200
    item = response.json()
    assert (item["id"], item["title"], item["description"], item["owner_id"]) == (
        item_id,
        title,
        description,
        account.id,
    )
    assert database.execute(
        "SELECT title, description, owner_id FROM item WHERE id = %s", (UUID(item_id),)
    ).fetchone() == (title, description, UUID(account.id))


@allure.feature("浏览器回归")
@allure.story("登录与会话")
def test_bad_password_displays_error_and_keeps_login_page(
    page: Page, account, submit_login
):
    submit_login(account.email, "different-password")
    expect(page.get_by_text("Incorrect email or password", exact=True)).to_be_visible()
    expect(page).to_have_url(re.compile(r"/login$"))


@allure.feature("浏览器回归")
@allure.story("条目操作")
def test_item_added_through_ui_survives_reload(
    items_page: Page, account, api, database
):
    title = "Created title"
    description = "Created through the browser"
    items_page.get_by_role("button", name="Add Item", exact=True).click()
    save_item(items_page, title, description)
    expect(items_page.get_by_role("cell", name=title, exact=True)).to_be_visible()

    response = api.get("items/", headers=account.headers)
    assert response.status_code == 200
    (item,) = response.json()["data"]
    items_page.reload()
    expect_persisted_item(
        items_page, api, database, account, item["id"], title, description
    )


@allure.feature("浏览器回归")
@allure.story("条目操作")
def test_item_edited_through_ui_survives_reload(
    items_page: Page, account, create_item, api, database
):
    item = create_item(
        account, title="Original title", description="Original description"
    )
    items_page.reload()
    row = item_row(items_page, item["id"])
    row.get_by_role("button", expanded=False).click()
    items_page.get_by_role("menuitem", name="Edit Item", exact=True).click()
    dialog = items_page.get_by_role("dialog", name="Edit Item")
    expect(dialog.get_by_label("Title")).to_have_value("Original title")
    expect(dialog.get_by_label("Description")).to_have_value("Original description")
    title = "Edited title"
    description = "Edited through the browser"
    save_item(items_page, title, description)
    expect(row.get_by_role("cell", name=title, exact=True)).to_be_visible()

    items_page.reload()
    expect_persisted_item(
        items_page, api, database, account, item["id"], title, description
    )


@allure.feature("浏览器回归")
@allure.story("条目操作")
def test_item_deleted_through_ui_stays_deleted_after_reload(
    items_page: Page, account, create_item, api, database
):
    item = create_item(account, title="Item to delete")
    items_page.reload()
    row = item_row(items_page, item["id"])
    row.get_by_role("button", expanded=False).click()
    items_page.get_by_role("menuitem", name="Delete Item", exact=True).click()
    dialog = items_page.get_by_role("dialog", name="Delete Item")
    dialog.get_by_role("button", name="Delete", exact=True).click()
    expect(dialog).to_be_hidden()
    expect(row).to_have_count(0)

    items_page.reload()
    expect(
        items_page.get_by_role("heading", name="You don't have any items yet")
    ).to_be_visible()
    assert api.get(f"items/{item['id']}", headers=account.headers).status_code == 404
    assert (
        database.execute(
            "SELECT id FROM item WHERE id = %s", (UUID(item["id"]),)
        ).fetchone()
        is None
    )


@allure.feature("浏览器回归")
@allure.story("登录与会话")
def test_logged_out_user_is_redirected_to_login(page: Page):
    page.goto("/items")
    expect(page).to_have_url(re.compile(r"/login$"))
    expect(page.get_by_role("button", name="Log In", exact=True)).to_be_visible()
