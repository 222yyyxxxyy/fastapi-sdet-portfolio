import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

import allure
import httpx
import pytest
from playwright.sync_api import Error, Page, expect

from qa_tests.database import connect_database
from qa_tests.residue import email_prefix

collect_ignore = [] if os.environ.get("QA_ENABLE_DRILL") == "1" else ["test_drill.py"]

# Preserve page layout while excluding text, controls with user input, and images.
SCREENSHOT_STYLE = """
*, *::before, *::after, *::placeholder {
    color: transparent !important;
    -webkit-text-fill-color: transparent !important;
    text-shadow: none !important;
    background-image: none !important;
    caret-color: transparent !important;
}
input, textarea, select, [contenteditable], img, svg, canvas, video,
iframe, object, embed { visibility: hidden !important; }
"""


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item):
    report = yield
    if report.failed and report.when in {"setup", "call"} and item.get_closest_marker("ui"):
        page = item.funcargs.get("page")
        output = item.funcargs.get("output_path")
        if page is not None and output is not None and not page.is_closed():
            masked = os.environ.get("QA_MASK_SCREENSHOTS") == "1"
            path = Path(output) / ("layout.png" if masked else "allure-failure.png")
            try:
                page.screenshot(path=path, style=SCREENSHOT_STYLE if masked else None,
                                animations="disabled", timeout=5000)
                allure.attach.file(str(path), name=path.name, attachment_type=allure.attachment_type.PNG)
            except (Error, OSError):
                pass
    return report


@pytest.fixture(scope="session")
def base_url() -> str:
    return os.environ.get("QA_BASE_URL", "http://127.0.0.1:8031").rstrip("/")


@pytest.fixture(scope="session")
def api(base_url: str) -> Iterator[httpx.Client]:
    with httpx.Client(base_url=f"{base_url}/api/v1/", timeout=10) as client:
        response = client.get("utils/health-check/")
        response.raise_for_status()
        assert response.json() is True
        yield client


@pytest.fixture
def database():
    with connect_database() as connection:
        yield connection


@pytest.fixture(scope="session")
def qa_email_prefix() -> str:
    return email_prefix(os.environ.get("QA_RUN_TOKEN") or uuid4().hex)


@dataclass(frozen=True)
class TestAccount:
    id: str
    email: str
    password: str = field(repr=False)
    token: str = field(repr=False)

    @property
    def headers(self) -> dict[str, str]:
        return {"Authorization": f"Bearer {self.token}"}


@pytest.fixture
def account_factory(
    api: httpx.Client, qa_email_prefix: str
) -> Iterator[Callable[[], TestAccount]]:
    emails: list[str] = []

    def create() -> TestAccount:
        email = f"{qa_email_prefix}{uuid4().hex[:24]}@example.com"
        password = f"Qa-{uuid4().hex}"
        emails.append(email)
        registration = api.post(
            "users/signup",
            json={"email": email, "password": password, "full_name": "QA User"},
        )
        registration.raise_for_status()
        login = api.post(
            "login/access-token", data={"username": email, "password": password}
        )
        login.raise_for_status()
        return TestAccount(
            registration.json()["id"], email, password, login.json()["access_token"]
        )

    # Track the generated email before signup in case the request commits but the client fails.
    # The owner foreign key cascades account deletion to its items.
    with connect_database(read_only=False) as cleanup_database:
        try:
            yield create
        finally:
            if emails:
                cleanup_database.execute(
                    'DELETE FROM "user" WHERE email = ANY(%s)', (emails,)
                )


@pytest.fixture
def account(account_factory: Callable[[], TestAccount]) -> TestAccount:
    return account_factory()


@pytest.fixture
def create_item(api: httpx.Client):
    def create(account: TestAccount, **fields):
        response = api.post("items/", headers=account.headers, json=fields)
        assert response.status_code == 200
        return response.json()

    return create


@pytest.fixture
def submit_login(page: Page) -> Callable[[str, str], None]:
    def submit(email: str, password: str) -> None:
        page.goto("/login")
        page.get_by_test_id("email-input").fill(email)
        page.get_by_test_id("password-input").fill(password)
        page.get_by_role("button", name="Log In", exact=True).click()

    return submit


@pytest.fixture
def items_page(page: Page, account: TestAccount, submit_login) -> Page:
    submit_login(account.email, account.password)
    expect(page.get_by_text("Welcome back, nice to see you again!")).to_be_visible()
    page.goto("/items")
    expect(page.get_by_role("heading", name="Items", exact=True)).to_be_visible()
    return page
