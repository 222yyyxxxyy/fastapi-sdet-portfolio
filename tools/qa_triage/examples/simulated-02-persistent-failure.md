# CI 测试失败诊断

- 本次共 25 条，通过 24，失败 1，错误 0，跳过 0。
- 本次报告 `tools/qa_triage/tests/fixtures/simulated/02-simulated-persistent-failure.xml`
- 上次共 25 条，通过 24，失败 1，错误 0，跳过 0。
- 上次报告 `tools/qa_triage/tests/fixtures/simulated/01-simulated-new-failure.xml`

## 状态变化

- 新增失败 0 条
- 持续失败 1 条
  - `qa_tests.test_api::test_unknown_item_returns_not_found`
- 恢复 0 条
- 新增用例 0 条
- 移除或缺失用例 0 条

## 失败排查线索

- `qa_tests.test_api::test_unknown_item_returns_not_found`（失败 / 断言）`AssertionError: 模拟重跑，再次收到 500`
