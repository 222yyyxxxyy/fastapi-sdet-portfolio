import os
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from uuid import uuid4

import httpx
import pytest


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
def account_factory(api: httpx.Client) -> Iterator[Callable[[], TestAccount]]:
    accounts: list[TestAccount] = []

    def create() -> TestAccount:
        email = f"qa-{uuid4().hex}@example.com"
        password = f"Qa-{uuid4().hex}"
        registration = api.post(
            "users/signup", json={"email": email, "password": password, "full_name": "QA User"}
        )
        registration.raise_for_status()
        login = api.post(
            "login/access-token", data={"username": email, "password": password}
        )
        login.raise_for_status()
        account = TestAccount(
            registration.json()["id"], email, password, login.json()["access_token"]
        )
        accounts.append(account)
        return account

    yield create

    errors = []
    for account in reversed(accounts):
        response = api.delete("users/me", headers=account.headers)
        if response.status_code != 200:
            errors.append(f"{account.id}: HTTP {response.status_code}")
    assert not errors, f"Test account cleanup failed: {errors}"


@pytest.fixture
def account(account_factory: Callable[[], TestAccount]) -> TestAccount:
    return account_factory()
