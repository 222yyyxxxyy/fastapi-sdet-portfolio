# 测试开发简历候选描述

候选描述的结果可通过本地归档和公开仓库 `main` 分支的 GitHub Actions 运行记录核对。对外投递时按实际分工核对贡献归属。[GitHub 仓库](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio)

## FastAPI 自动化回归

- 搭建 pytest、httpx 和 Playwright Chromium 回归，覆盖鉴权、账号隔离、分页、字段边界及条目 CRUD，新增独立数据库断言核对写入与刷新后的跨层一致性。本地归档记录 API 20 条、Chromium 5 条均通过。证据见 [回归实测摘要](../performance/results/20261225T062305726-local-perf/regression-proof.json) 和 [覆盖矩阵](../qa_tests/COVERAGE.md)。
- 实现用例级账号隔离、按账号精确清理和轮次级残留核查。本地归档的剩余测试账号和条目均为 0。用真实 Chromium 故障演练串联失败 JUnit、截图、trace 和服务日志。证据见 [残留与回归摘要](../performance/results/20261225T062305726-local-perf/regression-proof.json) 和 [演练诊断](../tools/qa_triage/examples/real-drill-no-baseline.json)。

**面试追问** · 测试断言中途失败，怎样确保清理和残留检查仍会执行？

**回答要点** · 注册账号前先登记完整测试邮箱，fixture 结束时按邮箱删除账号，依赖外键级联删除条目。API 失败后继续执行 UI，两项 pytest 结束后用轮次邮箱前缀计数。示例中可以从残留报告核对两个计数。

| 归属 | 可核对范围 |
| --- | --- |
| 模板自带功能 | FastAPI 用户认证、条目接口、React 页面、PostgreSQL 数据模型 |
| 本人新增工作 | 回归覆盖补强、跨层断言、故障演练、轮次残留检查和归档 |
| 待确认贡献 | 初始导入中的模板适配、原有回归用例和环境初始化脚本的分工 |

## FastAPI 分页性能优化

- 用 Locust 和 PostgreSQL 执行计划定位普通账号分页排序瓶颈，设计 `(owner_id, created_at DESC)` 复合索引并交付可回滚迁移。本机浅页 P95 轮次中位数由 62.70 ms 降至 32.49 ms，深页由 128.02 ms 降至 40.98 ms。证据见 [前后对照 CSV](../performance/results/20261225T062305726-local-perf/comparison.csv) 和 [实验报告](../performance/REPORT.md)。
- 对照索引前后分页数据与账号隔离，验证提速同时量化写入代价。相同批量插入探针的执行时间中位数由 58.570 ms 增至 73.578 ms，用于说明索引维护成本。证据见 [写入探针执行计划和逐轮统计](../performance/REPORT.md#写入和存储代价)。

**面试追问** · 为什么加了索引，深页和总数查询还会变慢？

**回答要点** · 复合索引按账号定位并提供时间顺序，免去列表排序。深页仍须遍历偏移量加页长的匹配索引项，精确总数仍扫描该账号的全部匹配项。缓存和可见性状态也会影响单次查询。用执行计划区分这些成本，把读收益和写入成本一起评估。

| 归属 | 可核对范围 |
| --- | --- |
| 模板自带功能 | 条目列表、普通账号过滤和原有分页语义 |
| 本人新增工作 | 隔离数据夹具、Locust 对照、执行计划分析、复合索引迁移和写入探针 |
| 待确认贡献 | 生产负载代表性、生产数据库迁移执行和线上收益 |

## CI 测试失败诊断 CLI

- 开发标准库 JUnit 诊断 CLI，支持分项与合并报告、参数化用例去重和基线差异，输出 Markdown/JSON。用 36 条单元测试验证解析、状态分类、CLI 退出码与证据路径处理。证据见 [CLI 验证记录](../tools/qa_triage/examples/验证记录.md)。
- 将诊断接入 PowerShell 入口和 GitHub Actions，按环境和用例范围选取基线，保留原测试失败状态并输出脱敏诊断。使用真实 Chromium 演练和同范围模拟报告验证失败归类及恢复路径。证据见 [验收记录](ACCEPTANCE.md) 和 [CLI 验证记录](../tools/qa_triage/examples/验证记录.md)。
- 定位 GitHub Actions 登录 shell 的退出码缺陷。Run #1（`5206807`）通过 36 条 CLI 单测和 25 条回归，数据库残留为 0，已生成 Job Summary 并上传 `qa-diagnostics`。步骤的显式 `exit "$code"` 触发 Ubuntu `~/.bash_logout`，其中的 `clear_console -q` 将退出码 0 覆写为 1，导致作业失败。提交 `6aaa222` 改用 `(exit "$code")` 后，Run #2 云端全绿，Job Summary 记录 25 条回归全部通过，上传 `qa-diagnostics` 和 `qa-baseline-junit`。[FastAPI regression #1](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51748625890)、[FastAPI regression #2](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51749779117)

**面试追问** · API/UI 跑失败以后怎样继续诊断，同时保留 CI 失败状态？

**回答要点** · pytest 步骤返回原退出码，诊断与上传步骤使用 `always()`。诊断比较经过脱敏的 JUnit，摘要只引用安全产物。使用同分支成功 JUnit 做基线，找不到时照常输出当轮信息。

| 归属 | 可核对范围 |
| --- | --- |
| 模板自带功能 | 被测应用及其常规测试入口 |
| 本人新增工作 | JUnit 诊断 CLI、基线选择、诊断证据关联、CI 编排与脱敏 |
| 待确认贡献 | Run #2 已在云端上传 `qa-baseline-junit`。跨运行下载和基线对比待后续运行记录核验（如 Run #3）。团队采用情况待确认。 |
