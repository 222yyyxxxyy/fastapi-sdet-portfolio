# 样本来源

- `historical/api.xml` 原样复制自仓库的 `artifacts/api.xml`，9 条通过。
- `historical/ui.xml` 原样复制自 `artifacts/ui.xml`，3 条通过。
- `historical/regression.xml` 原样复制自 `artifacts/regression.xml`，合并 12 条通过。
- `simulated/` 下的 3 份模拟报告沿用 `artifacts/runs/20261225T060817910-local-regression/{api,ui}.xml` 的套件分组和 25 个用例 ID，重新构造 XML。前两份为同一 API 用例注入模拟断言失败，第三份模拟恢复。
