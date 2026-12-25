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
| `residue.json` | 本轮测试账号的邮件前缀、数据库中剩余账号数和条目数 |
| `meta.json` | 运行编号、Git 提交与工作区是否有改动、运行环境、套件、UTC 起止时间、执行命令和各自退出码、总退出码与完成状态。`pytest_config` 记录规范化后的 `pytest.ini` SHA-256，`environment_variables` 记录本轮账号标记和演练开关，`residue_check` 记录检查命令与退出码 |
| `triage.md`、`triage.json` | 通过 `qa.ps1 triage` 生成的诊断摘要和结构化结果 |

元数据中的命令以仓库根目录为工作目录，使用记录的 Conda 环境。已存在的顶层 `artifacts/*.xml` 可以保留为历史样本。

## 用例标识与报告计数

用例唯一标识采用 `classname::name[参数]`。取 JUnit `testcase` 元素的 `classname` 和完整 `name`，例如 `qa_tests.test_api::test_invalid_item_title_is_rejected[payload0]`。无参数的用例省略方括号。

同一轮汇总采用一份合并报告，或采用一套分项报告（回归为 `api.xml` 和 `ui.xml`）。当两种报告都存在时，只选择其中一种计数。同一逻辑用例出现多条记录时，以完整标识归并，保留该用例的失败或错误状态。

## 可比基线

选择待比较运行之前、同套件且同环境的最近一次完整运行。环境至少区分 `local` 与 `ci`，并核对测试配置和用例范围。对于本地回归，两项 pytest 都完整执行并写出报告才算完整。用例失败仍可作为已完整运行的记录。中断、收集失败、缺失报告以及临时筛选用例的运行应排除。没有符合条件的历史运行时，记录为无可比基线。

本地用 `qa.ps1 triage [-RunId <run_id>]` 选择归档，省略编号时使用最新目录。选择基线时按 API、UI 分项核对完整用例标识集合、标准 pytest 命令、Conda 环境、Python 版本、应用地址、演练开关和 pytest 配置。旧归档的 pytest 配置回查其记录的 Git 提交，旧记录中未提交的配置改动无法从提交还原。故障演练只与其他完整、同范围的演练比较。如果当前轮存在部分 JUnit，仍可给出本轮摘要。

CI 从 `qa.yml` 的历史运行中选择运行编号早于本次、同源仓库、同分支且已成功完成的最近一轮。PR 使用源分支和源仓库，避免不同 fork 的同名分支混用。查询和下载由 `gh api` 和 `gh run download` 完成，使用步骤级 `GITHUB_TOKEN` 和 `actions: read` 权限，检出需要 `contents: read`。API/UI 都完整结束后再比较当前和历史分项 JUnit 的用例集合，并核对工作流、环境清单、pytest 配置和回归依赖清单的指纹。没有该运行的 JUnit 产物、查不到历史或配置和范围变更时，只生成本轮摘要。

## 失败状态

API 失败后仍运行 UI，按实际结果写入 JUnit、可获取的应用日志、Playwright 诊断材料和元数据。pytest 执行结束后检查残留，账号或条目计数非零时检查失败。总退出码优先采用按 API、UI 顺序遇到的第一个非零 pytest 退出码。测试均通过时，残留检查失败或诊断材料生成失败会使总退出码非零。报告或日志无法生成时，记录具体错误并保留已生成的文件。

## CI 产物

- 临时实验配置和原始报告写入 runner 工作区。CI 使用随机签名密钥和初始账号密码，测试账号也由 fixture 随机生成。
- 诊断使用重建的 JUnit，只保留用例标识、状态、时长和固定分类文案。服务日志保留 HTTP 方法、已知路由和状态码，去掉查询串和动态条目 ID。
- Chromium 可用且发生设置或断言失败时，保留遮盖文字、输入框和图像的页面布局截图。trace zip 保留操作名、时间和错误标记。请求头、请求和响应体、DOM 快照、源码、截图帧和其他 trace 资源在重建时全部舍弃。完整复盘可运行本地 `regression -Drill` 查看本地原始 trace。
- `qa-diagnostics` 显式上传脱敏 JUnit、服务日志、布局截图、动作 trace 和诊断 JSON/Markdown。步骤摘要使用同一份脱敏 Markdown。成功作业另上传 `qa-baseline-junit`，只含两份 JUnit 和配置指纹。
