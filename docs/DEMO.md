# 五分钟作品演示

演示前完成 [环境安装和前端构建](../README.md#首次安装)，从仓库根目录打开 Anaconda PowerShell。先执行 `qa.ps1 start` 准备本地服务。演示以已有的性能实测为输入。

## 00:00–02:00 · API、数据库与浏览器回归

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 status
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 regression
$qaRun = Get-ChildItem artifacts/runs -Directory -Filter '*-local-regression' |
    Sort-Object Name -Descending | Select-Object -First 1
Get-ChildItem $qaRun.FullName
Get-Content -LiteralPath (Join-Path $qaRun.FullName 'residue.json')
```

先展示 PostgreSQL `55432` 和应用 `8031` 的运行状态。pytest 依次输出 API 20 条通过和 Chromium 5 条通过。打开本轮目录指给观众看 `api.xml`、`ui.xml` 和 `server.log`，最后展示 `remaining_users` 与 `remaining_items` 均为 0。用 [覆盖矩阵](../qa_tests/COVERAGE.md) 说明浏览器刷新后如何核对 API 和数据库中的同一条目。

## 02:00–04:00 · 分页延迟与执行计划

```powershell
$perf = 'performance/results/20261225T062305726-local-perf'
Import-Csv "$perf/comparison.csv" |
    Format-Table scenario,before_p95_ms,after_p95_ms,before_error_pct,after_error_pct
Get-Content "$perf/baseline/deep-list.explain.txt"
Get-Content "$perf/indexed/deep-list.explain.txt"
```

先展示 CSV 中浅页和深页 P95 中位数及错误率，再看深页计划。基线有 `Sort Method: external merge`，加索引后是 `Index Scan`，仍向 `Limit` 交付 40,050 行。翻到 [性能报告](../performance/REPORT.md#写入和存储代价) 展示额外的写入时间、WAL 和存储成本。完整压测可在演示结束后用 `qa.ps1 perf` 本地复现。

## 04:00–05:00 · 诊断故障演练

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 regression -Drill
$drillExit = $LASTEXITCODE
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 triage
$drill = Get-ChildItem artifacts/runs -Directory -Filter '*-local-drill' |
    Sort-Object Name -Descending | Select-Object -First 1
$drillExit
Get-Content -LiteralPath (Join-Path $drill.FullName 'triage.md') -Encoding UTF8
Get-ChildItem (Join-Path $drill.FullName 'playwright') -Recurse -File
```

预期看到演练退出 1，诊断退出 0。摘要列出一条断言失败和同轮应用日志、截图与 trace。具备可比历史演练时还会显示状态变化。在 VS Code 打开失败截图即可快速展示画面；要复盘完整步骤，用 `conda run -n fastapi-qa314 python -m playwright show-trace <本轮 trace.zip>`。
