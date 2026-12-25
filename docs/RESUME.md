# 测试开发简历候选描述

候选描述的结果可通过本地归档和公开仓库 `main` 分支的 GitHub Actions 运行记录核对。对外投递时按实际分工核对贡献归属。[GitHub 仓库](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio)

## FastAPI 自动化回归

- 搭建 pytest、httpx 和 Playwright Chromium 回归，覆盖鉴权、账号隔离、分页、字段边界及条目 CRUD，新增独立数据库断言核对写入与刷新后的跨层一致性。本地归档记录 API 20 条、Chromium 5 条均通过。证据见 [回归实测摘要](../performance/results/20261225T062305726-local-perf/regression-proof.json) 和 [覆盖矩阵](../qa_tests/COVERAGE.md)。
- 实现用例级账号隔离、按账号精确清理和轮次级残留核查。本地归档的剩余测试账号和条目均为 0。用真实 Chromium 故障演练串联失败 JUnit、截图、trace 和服务日志。证据见 [残留与回归摘要](../performance/results/20261225T062305726-local-perf/regression-proof.json) 和 [演练诊断](../tools/qa_triage/examples/real-drill-no-baseline.json)。
- 接入 `allure-pytest` 与 Allure 2，使用功能标签、失败分类和附件定位回归问题。两轮本地回归各通过 25 条，第二轮展示两次运行的趋势。演练退出 1，仍生成带真实 Chromium 截图的断言失败报告。 [阶段 8a 验收](ACCEPTANCE.md#阶段-8a-allure-与增量门禁)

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

## Allure 报告、CI 产物脱敏与增量门禁

- 接入 `allure-pytest` 和 Allure CLI，直接使用 Allure 的报告展示、原生失败分类、截图附件和跨运行趋势。Run #4 从脱敏结果生成并上传 HTML 报告、JUnit 与 Allure 历史基线及诊断产物，25 条回归全过、数据库残留为 0。[FastAPI regression #4](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51767843437)
- 用 Python 标准库实现 `qa_ci_artifacts.py` 和 `qa-triage`，上传前清除 JUnit、日志、Allure 结果和 Chromium trace 中的凭据，对比同分支成功基线，在 Step Summary 展示新增失败、持续失败与恢复，并支持新增失败门禁。36 条单元测试全通过，本地故障演练验证门禁退出 1。[CLI 验证记录](../tools/qa_triage/examples/验证记录.md)、[阶段 8a 验收](ACCEPTANCE.md#阶段-8a-allure-与增量门禁)
- 修复 Bash 登录 shell 覆盖 pytest 退出码的问题，GitHub Actions 保留测试状态并自动继承同分支的 JUnit 基线与 Allure 历史。Allure 接入后 Run #4/#5 连续成功。Run #5 下载 Run #4 的基线，生成带历史趋势的报告，25 条回归全过，新增失败、持续失败和恢复各 0。[退出码缺陷与修复记录](ACCEPTANCE.md#allure-接入前的运行)、[FastAPI regression #5](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51768337594)

**面试追问** · API/UI 跑失败以后怎样继续诊断，同时保留 CI 失败状态？

**回答要点** · pytest 步骤通过 `(exit "$code")` 保留原退出码。`always()` 步骤从脱敏数据生成 Allure 报告，并把 JUnit 增量摘要写入 Step Summary。找不到可比基线时保留本轮报告和摘要。

| 归属 | 可核对范围 |
| --- | --- |
| 模板自带功能 | 被测应用及其常规测试入口 |
| 本人新增工作 | Allure 接入、CI 产物脱敏、同分支基线选择和 Step Summary 增量门禁 |
| 云端验证范围 | **通过**。提交 `497e006` 的 Run #4 和 #5 均生成并上传脱敏报告及基线。Run #5 继承 Run #4 的 JUnit 与 Allure 历史并完成增量对比。[阶段 8c 云端验收](ACCEPTANCE.md#阶段-8c-allure-云端验收) |
