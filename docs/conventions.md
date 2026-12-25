# 测试运行与诊断约定

## 运行编号

格式为 `YYYYMMDDTHHMMSSfff-<env>-<suite>`。时间使用 UTC，`fff` 为三位毫秒。环境取 `local` 或 `ci`，套件使用稳定的小写名称，例如 `regression`。本地故障演练用 `drill`，目录编号以 `-drill` 结尾。一次运行使用一个编号，重跑生成新编号。

## 结果目录

本地每轮回归使用 `artifacts/runs/<run_id>/`。CI 在临时 runner 中使用独立的原始报告目录和上传目录。

| 路径 | 内容 |
| --- | --- |
| `api.xml` | 正常回归的 API 和数据库断言 JUnit 报告 |
| `ui.xml` | Chromium UI 的 JUnit 报告 |
| `server.log` | 本轮结束时的应用日志快照，包含 uvicorn 的标准输出和错误输出 |
| `playwright/` | UI 失败时留存截图和 trace，通过时目录可以为空 |
| `allure-results/` | pytest 生成的 Allure 原始结果、截图附件，以及分类、环境和继承的历史 |
| `allure-report/` | Allure 2 生成的 HTML 报告，含分类、失败附件、趋势和供下一轮使用的 `history/` |
| `residue.json` | 本轮测试账号的邮件前缀、数据库中剩余账号数和条目数 |
| `meta.json` | 运行编号、Git 提交与工作区是否有改动、运行环境、套件、UTC 起止时间、执行命令和各自退出码、总退出码与完成状态。`pytest_config` 记录规范化后的 `pytest.ini` SHA-256，`environment_variables` 记录本轮账号标记、演练和截图脱敏开关，`residue_check` 记录检查命令与退出码 |
| `triage.md`、`triage.json` | 通过 `qa.ps1 triage` 生成的诊断摘要和结构化结果 |

元数据中的命令以仓库根目录为工作目录，使用记录的 Conda 环境。已存在的顶层 `artifacts/*.xml` 可以保留为历史样本。

## 用例标识与报告计数

用例唯一标识采用 `classname::name[参数]`。取 JUnit `testcase` 元素的 `classname` 和完整 `name`，例如 `qa_tests.test_api::test_invalid_item_title_is_rejected[missing]`。无参数的用例省略方括号。

同一轮汇总采用一份合并报告，或采用一套分项报告（回归为 `api.xml` 和 `ui.xml`）。当两种报告都存在时，只选择其中一种计数。同一逻辑用例出现多条记录时，以完整标识归并，保留该用例的失败或错误状态。

## 可比基线

选择待比较运行之前、同套件且同环境的最近一次完整运行。环境至少区分 `local` 与 `ci`，并核对测试配置和用例范围。对于本地回归，两项 pytest 都完整执行并写出报告才算完整。用例失败仍可作为已完整运行的记录。中断、收集失败、缺失报告以及临时筛选用例的运行应排除。没有符合条件的历史运行时，记录为无可比基线。

本地用 `qa.ps1 triage [-RunId <run_id>]` 选择归档，省略编号时使用最新目录。选择基线时按 API、UI 分项核对完整用例标识集合、标准 pytest 命令、Conda 环境、Python 版本、应用地址、演练开关和 pytest 配置。旧归档的 pytest 配置回查其记录的 Git 提交，旧记录中未提交的配置改动无法从提交还原。故障演练只与其他完整、同范围的演练比较。如果当前轮存在部分 JUnit，仍可给出本轮摘要。

本地 Allure 使用最近一次同套件、同环境、用例集合相同且具备 Allure 历史的完整运行。回归和演练的趋势各自延续。

CI 从 `qa.yml` 的历史运行中选择运行编号早于本次、同源仓库、同分支且已成功完成的最近一轮。PR 使用源分支和源仓库，避免不同 fork 的同名分支混用。查询和下载由 `gh api` 和 `gh run download` 完成，使用步骤级 `GITHUB_TOKEN` 和 `actions: read` 权限，检出需要 `contents: read`。API、UI 完整结束后，校验当前与基线的 JUnit 用例集合及工作流、依赖、pytest 和 Allure 分类配置指纹。基线可比时，JUnit 用于增量门禁，`allure-history/` 用于趋势。没有可比基线时仍生成本轮摘要和 Allure 报告。

## 失败状态

API 失败后仍运行 UI，按实际结果写入 JUnit、Allure 结果、可获取的应用日志、Playwright 证据和元数据。pytest 夹具结束后检查残留，再生成 Allure 报告。总退出码优先采用按 API、UI 顺序遇到的第一个非零 pytest 退出码。测试均通过时，残留检查或报告生成失败会使总退出码非零。

## CI 产物

- 临时实验配置和原始报告写入 runner 工作区。CI 使用随机签名密钥和初始账号密码，测试账号也由 fixture 随机生成。
- `qa_ci_artifacts.py` 按白名单重建上传数据。JUnit 保留用例标识、状态、时长和固定文案。日志保留 HTTP 方法、已知路由和状态码。Allure 结果 JSON 保留安全的标识、标签、计时和附件关联，错误消息使用固定文案。文本和日志附件同样走日志过滤，历史数据只保留已知字段。
- Chromium 可用且发生设置或断言失败时，保留遮盖文字、输入框和图像的页面布局截图。trace zip 保留操作名、时间和错误标记。请求头、请求和响应体、DOM 快照、源码、截图帧和其他 trace 资源在重建时全部舍弃。完整复盘可运行本地 `regression -Drill` 查看本地原始 trace。
- Allure 从脱敏后的结果生成 `allure-report`，负责报告展示、失败分类、附件和历史趋势。`qa-diagnostics` 上传脱敏 JUnit、服务日志、布局截图、动作 trace 和增量 JSON/Markdown。`qa-triage` 在 Step Summary 写入新增失败、持续失败和恢复，有可比基线时对新增失败返回 `1`。
- 成功作业上传 `qa-baseline`，包含两份脱敏 JUnit、配置指纹和 `allure-history/`。本地完整截图、原始 trace 和 Allure 原始结果供本机排查。带 Allure 的工作流待推送后完成云端验证。
