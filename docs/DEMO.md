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
$allure = Join-Path $env:LOCALAPPDATA 'FastapiQa/tools/allure-2.34.1/bin/allure.bat'
& $allure open (Join-Path $qaRun.FullName 'allure-report')
```

展示 API 20 条和 Chromium 5 条通过，以及 `remaining_users` 与 `remaining_items` 均为 0。切到 Allure 的 Behaviors 看功能标签，连续两轮后可展示 History Trend。用 [覆盖矩阵](../qa_tests/COVERAGE.md) 说明浏览器刷新后如何核对 API 和数据库中的同一条目。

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
& $allure open (Join-Path $drill.FullName 'allure-report')
```

演练预期退出 1，诊断退出 0。在 Allure 的 Categories 打开「断言失败」，点击用例查看 Chromium 截图。完整 trace 可以在本机用 `conda run -n fastapi-qa314 python -m playwright show-trace <本轮 trace.zip>` 复盘。

展示 [验收记录](ACCEPTANCE.md) 中的 CI 本地复跑。Allure 提供报告、分类、附件和历史趋势。`qa_ci_artifacts.py` 提供上传前脱敏，`qa-triage` 提供 Step Summary 增量摘要和新增失败门禁。带 Allure 的工作流待推送后验证。
