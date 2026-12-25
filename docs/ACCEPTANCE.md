# 验收与证据

表中的 `artifacts/` 链接指向本机生成的文件。克隆后执行复现命令可生成当前机器上的新归档。性能结果和 CLI 演练样例随仓库保存。 [复现命令](../README.md#一键入口)

## 阶段 8a Allure 与增量门禁

Allure 2.34.1 负责报告展示、失败分类、截图附件和历史趋势。`qa_ci_artifacts.py` 负责上传前脱敏，`qa-triage` 在 GitHub Step Summary 展示与同分支成功基线的增量变化，并对新增失败设门禁。下表记录本地回归和故障演练。云端报告生成、上传与历史继承见 [GitHub Actions 云端实测](#github-actions-云端实测)。

| 验收项 | 实测结果 | 证据 |
| --- | --- | --- |
| 第一轮 `regression` | 退出 0，API 20/20（5.07 秒），Chromium 5/5（9.73 秒），账号和条目残留均为 0 | [执行日志](../artifacts/stage8a/regression-1.log)、[残留](../artifacts/runs/20261225T095341991-local-regression/residue.json) |
| 第二轮 `regression` | 退出 0，API 20/20（5.82 秒），Chromium 5/5（10.64 秒），账号和条目残留均为 0，Allure 趋势包含两轮各 25 条通过 | [执行日志](../artifacts/stage8a/regression-2.log)、[趋势 JSON](../artifacts/runs/20261225T095406634-local-regression/allure-report/widgets/history-trend.json)、[残留](../artifacts/runs/20261225T095406634-local-regression/residue.json) |
| `regression -Drill` | Chromium 1 条预期失败（3.30 秒），退出 1，账号和条目残留均为 0，Allure 命中「断言失败」，真实 PNG 26,824 字节 | [演练日志](../artifacts/stage8a/drill-final.log)、[分类 JSON](../artifacts/runs/20261225T095755488-local-drill/allure-report/widgets/categories.json)、[残留](../artifacts/runs/20261225T095755488-local-drill/residue.json)、[报告附件目录](../artifacts/runs/20261225T095755488-local-drill/allure-report/data/attachments/) |
| 本地 `triage` 与单测 | 默认入口和指定回归轮次均成功，36 条 CLI 单测通过（0.29 秒） | [入口日志](../artifacts/stage8a/triage.log)、[单测日志](../artifacts/stage8a/triage-unit.log) |
| CI 本地等价复跑 | 用正常轮次生成基线。用相同 25 条用例的报告模拟 1 条新增失败，门禁退出 1，报告仍生成，趋势保留两轮，PNG、文本、ZIP 附件各 1 个 | [增量摘要](../artifacts/stage8a/replay-verified/failure-diagnostics/triage.md)、[脱敏截图](../artifacts/stage8a/replay-verified/failure-diagnostics/playwright/failure-01/layout.png)、[CI 趋势](../artifacts/stage8a/replay-verified/failure-allure-report/widgets/history-trend.json) |
| 上传前脱敏 | 从原始 Chromium trace 确认实际 JWT，加入 5 个本机配置凭据值和探针。扫描脱敏 `allure-results`、HTML 报告、诊断与基线文件名、内容和解压后的 ZIP 成员，敏感命中为 0 | [本地验证脚本](../artifacts/stage8a/verify_ci.py)、[脱敏日志](../artifacts/stage8a/verify-ci.log) |
| 工作流和服务 | actionlint 1.7.12 与 ShellCheck 0.11.0 检查 0 错误。停止服务后，端口 8031 和 55432 均无监听 | [静态检查日志](../artifacts/stage8a/workflow-check.log)、[停止与端口检查](../artifacts/stage8a/services.log) |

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
| GitHub runner 在线执行，从脱敏结果生成 Allure HTML 并上传报告、基线和诊断 | 通过 | Run #4 与 #5 均成功上传 `allure-report`、`qa-baseline`、`qa-diagnostics`。[FastAPI regression #4](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51767843437)、[FastAPI regression #5](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51768337594) |
| 使用 `actions: read` 跨运行下载同分支 `qa-baseline`，继承 JUnit 基线与 Allure 历史 | 通过 | Run #5 下载 Run #4 的基线，生成带历史趋势的报告。Job Summary 记录新增失败、持续失败和恢复各 0。[FastAPI regression #5](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51768337594) |

## GitHub Actions 云端实测

### 阶段 8c Allure 云端验收

两轮均使用公开仓库 `main` 分支的提交 `497e006`，状态均为 `Success`，各 0 错误。记录由指挥者核验。[GitHub 仓库](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio)

| 运行 | 触发 | 总耗时 / `regression` 作业 | 上传产物 |
| --- | --- | --- | --- |
| [FastAPI regression #4](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51767843437) | `push` | `2m 4s` / `1m 58s` | `allure-report`（`1010 KB`）、`qa-baseline`（`3.41 KB`）、`qa-diagnostics`（`2.43 KB`） |
| [FastAPI regression #5](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51768337594) | `workflow_dispatch` | `2m 8s` / `2m 1s` | `allure-report`（`1010 KB`）、`qa-baseline`（`3.94 KB`）、`qa-diagnostics`（`2.44 KB`） |

- **Run #4** 校验 SHA-256 后安装 Allure `2.34.1`，36 条 CLI 单测和 25 条回归（20 API、5 Chromium UI）全过，数据库残留为 0。由脱敏结果生成 Allure HTML，归档 `qa-baseline` 含 JUnit 和 Allure `history/`。Job Summary 的「回归增量摘要」显示「本次共 25 条，通过 25，失败 0，错误 0，跳过 0」和「无可比基线，本轮只统计执行结果」。Run #3 使用旧版产物名 `qa-baseline-junit`。
- **Run #5** 的 `Download last successful baseline for this branch` 下载了 Run #4 的 `qa-baseline`，日志显示 `Baseline candidate run: 51767843437`。`Generate Allure HTML from redacted results` 继承 Allure 历史，输出 `Report successfully generated to artifacts/ci-allure-report`。Job Summary 的「回归增量摘要」显示「本次共 25 条，通过 25，失败 0，错误 0，跳过 0」，新增失败、持续失败和恢复各为 0。`qa-baseline` 从 `3.41 KB` 增至 `3.94 KB`，反映历史累计。

云端 Run #5 验证了有基线时的增量对比。新增失败触发门禁并返回退出码 1 的证据见 [本地 CI 等价复跑](#阶段-8a-allure-与增量门禁)。

### Allure 接入前的运行

- Run #1 使用提交 `5206807`，总耗时 `2m 20s`，状态为 `Failure`。36 条 CLI 单测和 25 条回归均通过，日志显示 `API pytest exit code: 0` 和 `UI pytest exit code: 0`，数据库残留为 0。Job Summary 正常渲染，并上传 `qa-diagnostics`（`2.22 KB`）。缺陷定位到 `bash -leo pipefail` 登录 shell 中的显式 `exit "$code"`，它触发 Ubuntu `~/.bash_logout` 执行 `clear_console -q`，将退出码 0 覆写为 1。[FastAPI regression #1](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51748625890)
- Run #2 使用提交 `6aaa222`，将 API、Chromium 和诊断步骤的退出改为 `(exit "$code")`。总耗时 `2m 16s`，`regression` 作业耗时 `2m 9s`，状态为 `Success`，云端全绿且 0 错误。Job Summary 显示“本次共 25 条，通过 25，失败 0，错误 0，跳过 0”和“首次分析（无基线），仅展示本轮摘要”。成功上传 `qa-diagnostics`（`2.21 KB`）和 `qa-baseline-junit`（`1.15 KB`）。[FastAPI regression #2](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51749779117)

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
