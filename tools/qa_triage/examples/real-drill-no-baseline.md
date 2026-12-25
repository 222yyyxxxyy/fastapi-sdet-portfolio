# CI 测试失败诊断

- 本次共 1 条，通过 0，失败 1，错误 0，跳过 0。
- 本次报告 `artifacts/runs/20261225T060915870-local-drill/ui.xml`

首次分析（无基线），仅展示本轮摘要。

## 失败排查线索

- `qa_tests.test_drill::test_drill_captures_missing_item_in_browser[chromium]`（失败 / 断言）`AssertionError: 故障演练预期失败：条目页不存在该标题`
  - 截图 `artifacts/runs/20261225T060915870-local-drill/playwright/qa-tests-test-drill-py-test-drill-captures-missing-item-in-browser-chromium/test-failed-1.png`
  - Trace `artifacts/runs/20261225T060915870-local-drill/playwright/qa-tests-test-drill-py-test-drill-captures-missing-item-in-browser-chromium/trace.zip`

## 本轮证据文件

- 应用日志 `artifacts/runs/20261225T060915870-local-drill/server.log`
