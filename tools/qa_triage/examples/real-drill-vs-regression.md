# CI 测试失败诊断

- 本次共 1 条，通过 0，失败 1，错误 0，跳过 0。
- 本次报告 `artifacts/runs/20261225T060915870-local-drill/ui.xml`
- 上次共 25 条，通过 25，失败 0，错误 0，跳过 0。
- 上次报告 `artifacts/runs/20261225T060817910-local-regression/api.xml`、`artifacts/runs/20261225T060817910-local-regression/ui.xml`

## 警告

- `用例范围不同：本次 1 条，上次 25 条。新增 1 条，移除或缺失 25 条。改名也会按新增与移除显示，缺失用例不计为恢复。`
- `运行环境或套件不同：本次 local/drill，上次 local/regression。`

## 状态变化

- 新增失败 1 条
  - `qa_tests.test_drill::test_drill_captures_missing_item_in_browser[chromium]`
- 持续失败 0 条
- 恢复 0 条
- 新增用例 1 条
  - `qa_tests.test_drill::test_drill_captures_missing_item_in_browser[chromium]`
- 移除或缺失用例 25 条
  - `qa_tests.test_api::test_anonymous_user_cannot_list_items`
  - `qa_tests.test_api::test_invalid_item_title_is_rejected[empty]`
  - `qa_tests.test_api::test_invalid_item_title_is_rejected[missing]`
  - `qa_tests.test_api::test_item_field_length_boundary[max-description-create]`
  - `qa_tests.test_api::test_item_field_length_boundary[max-description-update]`
  - `qa_tests.test_api::test_item_field_length_boundary[max-title-create]`
  - `qa_tests.test_api::test_item_field_length_boundary[max-title-update]`
  - `qa_tests.test_api::test_item_field_length_boundary[over-max-description-create]`
  - `qa_tests.test_api::test_item_field_length_boundary[over-max-description-update]`
  - `qa_tests.test_api::test_item_field_length_boundary[over-max-title-create]`
  - `qa_tests.test_api::test_item_field_length_boundary[over-max-title-update]`
  - `qa_tests.test_api::test_item_lifecycle_is_persisted_in_postgresql`
  - `qa_tests.test_api::test_item_pagination_uses_owner_total_and_offset[first-page]`
  - `qa_tests.test_api::test_item_pagination_uses_owner_total_and_offset[offset-page]`
  - `qa_tests.test_api::test_item_pagination_uses_owner_total_and_offset[out-of-range]`
  - `qa_tests.test_api::test_item_pagination_uses_owner_total_and_offset[partial-last-page]`
  - `qa_tests.test_api::test_items_are_isolated_between_accounts`
  - `qa_tests.test_api::test_login_token_identifies_registered_account`
  - `qa_tests.test_api::test_unknown_item_returns_not_found`
  - `qa_tests.test_api::test_wrong_password_is_rejected`
  - `qa_tests.test_ui::test_bad_password_displays_error_and_keeps_login_page[chromium]`
  - `qa_tests.test_ui::test_item_added_through_ui_survives_reload[chromium]`
  - `qa_tests.test_ui::test_item_deleted_through_ui_stays_deleted_after_reload[chromium]`
  - `qa_tests.test_ui::test_item_edited_through_ui_survives_reload[chromium]`
  - `qa_tests.test_ui::test_logged_out_user_is_redirected_to_login[chromium]`

## 失败排查线索

- `qa_tests.test_drill::test_drill_captures_missing_item_in_browser[chromium]`（失败 / 断言）`AssertionError: 故障演练预期失败：条目页不存在该标题`
  - 截图 `artifacts/runs/20261225T060915870-local-drill/playwright/qa-tests-test-drill-py-test-drill-captures-missing-item-in-browser-chromium/test-failed-1.png`
  - Trace `artifacts/runs/20261225T060915870-local-drill/playwright/qa-tests-test-drill-py-test-drill-captures-missing-item-in-browser-chromium/trace.zip`

## 本轮证据文件

- 应用日志 `artifacts/runs/20261225T060915870-local-drill/server.log`
