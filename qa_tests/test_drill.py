import allure
import pytest
from playwright.sync_api import Page, expect

pytestmark = [pytest.mark.ui, pytest.mark.drill]


@allure.feature("故障演练")
@allure.story("浏览器断言与证据")
def test_drill_captures_missing_item_in_browser(items_page: Page, account, create_item):
    title = "QA drill item"
    create_item(account, title=title)
    items_page.reload()
    expect(items_page.get_by_role("cell", name=title, exact=True)).to_be_visible()
    missing_item = items_page.get_by_role(
        "cell", name="QA drill intentionally missing", exact=True
    )
    expect(missing_item, "故障演练预期失败：条目页不存在该标题").to_be_visible(
        timeout=1000
    )
