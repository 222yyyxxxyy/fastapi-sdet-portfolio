# 验收与证据

表中的 `artifacts/` 链接指向本机生成的文件。首次克隆后执行 [复现命令](../README.md#一键入口) 可重建本地归档。性能结果和 CLI 演练样例随仓库保存。

## 自动化回归

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 实际 FastAPI、React、PostgreSQL 可启动，API 和 Chromium 各自生成 JUnit | 通过 | [运行元数据](../artifacts/runs/20261225T064753125-local-regression/meta.json)、[API JUnit](../artifacts/runs/20261225T064753125-local-regression/api.xml)、[UI JUnit](../artifacts/runs/20261225T064753125-local-regression/ui.xml) |
| API 覆盖鉴权、账号归属、CRUD、分页及字段边界，并独立核对数据库 | 通过 | [覆盖矩阵](../qa_tests/COVERAGE.md)、[API 用例](../qa_tests/test_api.py) |
| Chromium 覆盖未登录、错误密码与登录后 CRUD，刷新后核对 API 和数据库 | 通过 | [UI 用例](../qa_tests/test_ui.py)、[回归摘要](../performance/results/20261225T062305726-local-perf/regression-proof.json) |
| 正常回归及真实演练完成后均无本轮账号、条目残留 | 通过 | [正常回归残留](../artifacts/runs/20261225T064753125-local-regression/residue.json)、[真实演练残留](../artifacts/runs/20261225T060915870-local-drill/residue.json) |
| 真实 Chromium 演练返回非零，保留失败 JUnit、页面截图、trace 和应用日志 | 通过 | [演练归档](../artifacts/runs/20261225T060915870-local-drill/)、[演练诊断](../artifacts/runs/20261225T060915870-local-drill/triage.json) |

## 分页性能优化

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 性能负载使用独立的应用、数据库和本机夹具，回归库无性能数据残留 | 通过 | [实验元数据](../performance/results/20261225T062305726-local-perf/meta.json)、[回归库审计](../performance/results/20261225T062305726-local-perf/qa-audit.json) |
| 对浅页、深页作多轮前后对照，保留逐请求样本、轮次指标和 SQL 执行计划 | 通过 | [样本 CSV](../performance/results/20261225T062305726-local-perf/baseline/round-01-deep.csv)、[逐轮指标](../performance/results/20261225T062305726-local-perf/rounds.csv)、[深页基线计划](../performance/results/20261225T062305726-local-perf/baseline/deep-list.explain.txt)、[深页索引计划](../performance/results/20261225T062305726-local-perf/indexed/deep-list.explain.txt) |
| 两个场景的 P95 降幅超过各自基线波动，错误率未上升。记录写入和存储代价 | 通过 | [指标对照](../performance/results/20261225T062305726-local-perf/comparison.csv)、[性能报告](../performance/REPORT.md) |
| 分页、总数和归属语义在两种索引状态下均正确，迁移可升级、降级与恢复 | 通过 | [基线正确性](../performance/results/20261225T062305726-local-perf/baseline/correctness.json)、[索引正确性](../performance/results/20261225T062305726-local-perf/indexed/correctness.json)、[迁移降级](../performance/results/20261225T062305726-local-perf/migration-downgrade.json)、[迁移恢复](../performance/results/20261225T062305726-local-perf/migration-restored.json) |

## JUnit 诊断与 GitHub Actions

| 验收项 | 状态 | 证据 |
| --- | --- | --- |
| 独立 Conda 环境安装运行，JUnit 支持合并和分项，参数化去重与空报告有测试 | 通过 | [环境清单](../tools/qa_triage/environment.yml)、[单元测试](../tools/qa_triage/tests/test_triage.py)、[阶段 3 验证记录](../tools/qa_triage/examples/验证记录.md) |
| 输出 Markdown 和 JSON，区分新增失败、持续失败、恢复、范围变化与无基线 | 通过 | [新增失败](../tools/qa_triage/examples/simulated-01-new-failure.json)、[持续失败](../tools/qa_triage/examples/simulated-02-persistent-failure.json)、[恢复](../tools/qa_triage/examples/simulated-03-recovered.json)、[无基线](../tools/qa_triage/examples/real-drill-no-baseline.json) |
| `qa.ps1 triage` 支持最新及指定轮次，选择本地可比基线并落盘两种输出 | 通过 | [正常回归诊断](../artifacts/runs/20261225T064753125-local-regression/triage.md)、[正常回归 JSON](../artifacts/runs/20261225T064753125-local-regression/triage.json)、[指定演练摘要](../artifacts/runs/20261225T060915870-local-drill/triage.md) |
| 工作流通过 actionlint，PR/push 执行 API、UI 和 CLI 测试，正式压测仅在本地运行 | 通过 | [工作流](../.github/workflows/qa.yml)、[actionlint 日志](../artifacts/stage4/actionlint.log)、[本地性能入口](../README.md#项目-2--fastapi-分页性能优化) |
| 本地同序验证正常归档、失败后继续诊断、摘要写出、脱敏收集和失败状态保留 | 通过 | [成功摘要](../artifacts/stage4/success-step-summary.md)、[失败摘要](../artifacts/stage4/failure-step-summary.md)、[失败退出状态](../artifacts/stage4/failure-outcomes.json)、[脱敏检查](../artifacts/stage4/artifact-check.log)、[失败归档](../artifacts/stage4/failure-diagnostics.zip) |
| GitHub runner 在线执行、跨运行下载和真实产物上传 | 阻塞 | 当前仓库无远程。云端运行尚未发生，以 GitHub Actions 的真实运行记录为准。[工作流](../.github/workflows/qa.yml) |

## 阶段 4 本地验证

- 使用已有 Windows Conda 环境、后台应用、PostgreSQL 和已构建前端。统一入口正常回归退出 0，API 20 条通过（4.73 秒）、Chromium 5 条通过（9.33 秒）、数据库残留均为 0。默认 `triage` 选中 `20261225T063537315-local-regression`，指定历史演练得到无可比基线的摘要。CLI 单元测试为 36 条通过（0.40 秒）。
- [本地等价脚本](../artifacts/stage4/equivalent.ps1) 按 API、Chromium、残留检查、脱敏和 triage、步骤摘要、归档收集顺序执行。成功轮 API 20 条通过（4.77 秒），Chromium 5 条通过（8.93 秒）。失败轮通过 [本地 pytest 注入插件](../artifacts/stage4/stage4_inject.py) 在真实测试执行后人为置入两条断言失败，用例集合保持一致。API 19 条通过、1 条失败（5.68 秒），Chromium 4 条通过、1 条失败（9.64 秒）。使用成功轮的脱敏 JUnit 模拟下载的基线，诊断识别 2 条新增失败，诊断退出 0，本地等价作业保留失败退出 1。两轮残留检查均退出 0。等价流程读取本地基线目录，把步骤摘要写入文件并打包为 ZIP。
- 本地 [脱敏检查](../artifacts/stage4/artifact-check.log) 在原始 JUnit 和日志中命中注入的假凭据，在原始 trace 中命中真实测试 JWT。检查了 ZIP 成员、文本内容、嵌套 trace 和本机配置中的 4 个凭据值，上传目录的模拟包中均未检出这些凭据。人工查看了 [脱敏截图](../artifacts/stage4/failure-diagnostics/playwright/failure-01/layout.png)，并用 [Chromium Trace Viewer](../artifacts/stage4/trace-viewer.log) 验证动作仍可读取。
- actionlint 1.7.12 取自 [官方发布页](https://github.com/rhysd/actionlint/releases/tag/v1.7.12)，Windows AMD64 ZIP SHA-256 核对值为 `6E7241B51E6817EA6A047693D8E6FED13B31819C9A0DD6C5A726E1592D22F6E9`。同时使用 [ShellCheck 0.11.0](https://github.com/koalaman/shellcheck/releases/tag/v0.11.0) 检查内嵌 Bash。actionlint 退出 0，报告 0 个错误。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 regression
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 triage
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 triage -RunId 20261225T060915870-local-drill
conda run --no-capture-output -n qa-triage python -m pytest tools/qa_triage/tests
& "$env:LOCALAPPDATA/FastapiQa/tools/actionlint-1.7.12/actionlint.exe" -verbose .github/workflows/qa.yml
powershell -NoProfile -ExecutionPolicy Bypass -File artifacts/stage4/equivalent.ps1 -EvidenceRoot artifacts/stage4/recheck
conda run --no-capture-output -n qa-triage python artifacts/stage4/check_artifacts.py
conda run --no-capture-output -n qa-triage python artifacts/stage4/check_docs.py
```
