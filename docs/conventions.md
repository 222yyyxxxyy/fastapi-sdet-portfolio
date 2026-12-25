# 测试运行与诊断约定

## 运行编号

格式为 `YYYYMMDDTHHMMSSfff-<env>-<suite>`。时间使用 UTC，`fff` 为三位毫秒。环境取 `local` 或 `ci`，套件使用稳定的小写名称，例如 `regression`。本地故障演练用 `drill`，目录编号以 `-drill` 结尾。一次运行使用一个编号，重跑生成新编号。

## 结果目录

每轮回归使用 `artifacts/runs/<run_id>/`。

| 路径 | 内容 |
| --- | --- |
| `api.xml` | 正常回归的 API 和数据库断言 JUnit 报告 |
| `ui.xml` | Chromium UI 的 JUnit 报告 |
| `server.log` | 本轮结束时的应用日志快照，包含 uvicorn 的标准输出和错误输出 |
| `playwright/` | UI 失败时留存截图和 trace，通过时目录可以为空 |
| `residue.json` | 本轮测试账号的邮件前缀、数据库中剩余账号数和条目数 |
| `meta.json` | 运行编号、Git 提交与工作区是否有改动、运行环境、套件、UTC 起止时间、执行命令和各自退出码、总退出码与完成状态。`environment_variables` 记录本轮账号标记和演练开关，`residue_check` 记录检查命令与退出码 |

元数据中的命令以仓库根目录为工作目录，使用记录的 Conda 环境。已存在的顶层 `artifacts/*.xml` 可以保留为历史样本。

## 用例标识与报告计数

用例唯一标识采用 `classname::name[参数]`。取 JUnit `testcase` 元素的 `classname` 和完整 `name`，例如 `qa_tests.test_api::test_invalid_item_title_is_rejected[payload0]`。无参数的用例省略方括号。

同一轮汇总采用一份合并报告，或采用一套分项报告（回归为 `api.xml` 和 `ui.xml`）。当两种报告都存在时，只选择其中一种计数。同一逻辑用例出现多条记录时，以完整标识归并，保留该用例的失败或错误状态。

## 可比基线

选择待比较运行之前、同套件且同环境的最近一次完整运行。环境至少区分 `local` 与 `ci`，并核对测试配置和用例范围。对于本地回归，两项 pytest 都完整执行并写出报告才算完整。用例失败仍可作为已完整运行的记录。中断、收集失败、缺失报告以及临时筛选用例的运行应排除。没有符合条件的历史运行时，记录为无可比基线。

## 失败状态

API 失败后仍运行 UI，按实际结果写入 JUnit、可获取的应用日志、Playwright 诊断材料和元数据。pytest 执行结束后检查残留，账号或条目计数非零时检查失败。总退出码优先采用按 API、UI 顺序遇到的第一个非零 pytest 退出码。测试均通过时，残留检查失败或诊断材料生成失败会使总退出码非零。报告或日志无法生成时，记录具体错误并保留已生成的文件。
