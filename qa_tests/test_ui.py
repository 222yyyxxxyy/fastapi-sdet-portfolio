import re
from uuid import uuid4

import pytest
from playwright.sync_api import Page, expect

pytestmark = pytest.mark.ui


def submit_login(page: Page, email: str, password: str) -> None:
    page.goto("/login")
    page.get_by_test_id("email-input").fill(email)
    page.get_by_test_id("password-input").fill(password)
    page.get_by_role("button", name="Log In", exact=True).click()


def test_bad_password_displays_error_and_keeps_login_page(page: Page, account):
    submit_login(page, account.email, "different-password")
    expect(page.get_by_text("Incorrect email or password", exact=True)).to_be_visible()
    expect(page).to_have_url(re.compile(r"/login$"))


def test_item_added_through_ui_survives_reload(page: Page, account):
    submit_login(page, account.email, account.password)
    expect(page.get_by_text("Welcome back, nice to see you again!")).to_be_visible()

    page.goto("/items")
    expect(page.get_by_role("heading", name="Items", exact=True)).to_be_visible()
    page.get_by_role("button", name="Add Item").click()
    dialog = page.get_by_role("dialog")
    title = f"QA item {uuid4().hex[:12]}"
    dialog.get_by_label("Title").fill(title)
    dialog.get_by_label("Description").fill("Created through the browser")
    dialog.get_by_role("button", name="Save").click()

    expect(dialog).to_be_hidden()
    row = page.get_by_role("row").filter(has=page.get_by_text(title, exact=True))
    expect(row).to_be_visible()
    page.reload()
    expect(row).to_contain_text("Created through the browser")


def test_logged_out_user_is_redirected_to_login(page: Page):
    page.goto("/items")
    expect(page).to_have_url(re.compile(r"/login$"))
    expect(page.get_by_role("button", name="Log In", exact=True)).to_be_visible()
