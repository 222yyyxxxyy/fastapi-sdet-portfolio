# CI 测试失败诊断

- 本次共 12 条，通过 12，失败 0，错误 0，跳过 0。
- 本次报告 `artifacts/api.xml`、`artifacts/regression.xml`、`artifacts/ui.xml`

首次分析（无基线），仅展示本轮摘要。

## 警告

- `本次报告：重复用例：qa_tests.test_api::test_anonymous_user_cannot_list_items 出现 2 次（passed，报告 artifacts/api.xml、artifacts/regression.xml），按 passed 计 1 条。`
- `本次报告：重复用例：qa_tests.test_api::test_invalid_item_title_is_rejected[payload0] 出现 2 次（passed，报告 artifacts/api.xml、artifacts/regression.xml），按 passed 计 1 条。`
- `本次报告：重复用例：qa_tests.test_api::test_invalid_item_title_is_rejected[payload1] 出现 2 次（passed，报告 artifacts/api.xml、artifacts/regression.xml），按 passed 计 1 条。`
- `本次报告：重复用例：qa_tests.test_api::test_invalid_item_title_is_rejected[payload2] 出现 2 次（passed，报告 artifacts/api.xml、artifacts/regression.xml），按 passed 计 1 条。`
- `本次报告：重复用例：qa_tests.test_api::test_item_lifecycle_is_persisted_in_postgresql 出现 2 次（passed，报告 artifacts/api.xml、artifacts/regression.xml），按 passed 计 1 条。`
- `本次报告：重复用例：qa_tests.test_api::test_items_are_isolated_between_accounts 出现 2 次（passed，报告 artifacts/api.xml、artifacts/regression.xml），按 passed 计 1 条。`
- `本次报告：重复用例：qa_tests.test_api::test_login_token_identifies_registered_account 出现 2 次（passed，报告 artifacts/api.xml、artifacts/regression.xml），按 passed 计 1 条。`
- `本次报告：重复用例：qa_tests.test_api::test_unknown_item_returns_not_found 出现 2 次（passed，报告 artifacts/api.xml、artifacts/regression.xml），按 passed 计 1 条。`
- `本次报告：重复用例：qa_tests.test_api::test_wrong_password_is_rejected 出现 2 次（passed，报告 artifacts/api.xml、artifacts/regression.xml），按 passed 计 1 条。`
- `本次报告：重复用例：qa_tests.test_ui::test_bad_password_displays_error_and_keeps_login_page[chromium] 出现 2 次（passed，报告 artifacts/regression.xml、artifacts/ui.xml），按 passed 计 1 条。`
- `本次报告：重复用例：qa_tests.test_ui::test_item_added_through_ui_survives_reload[chromium] 出现 2 次（passed，报告 artifacts/regression.xml、artifacts/ui.xml），按 passed 计 1 条。`
- `本次报告：重复用例：qa_tests.test_ui::test_logged_out_user_is_redirected_to_login[chromium] 出现 2 次（passed，报告 artifacts/regression.xml、artifacts/ui.xml），按 passed 计 1 条。`
