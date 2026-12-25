# Python 测试开发作品集

三个项目以同一个 FastAPI、React 和 PostgreSQL 应用为被测系统，分别交付回归测试、分页性能实验和 JUnit 失败诊断。应用源自 [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template/tree/7578e890e346fad139e34ce8900fd6b72ef7ccb1)，保留 [MIT 许可和署名](LICENSE)。

本地被测版本的 UUID 迁移使用 PostgreSQL 内置的 `gen_random_uuid()`，兼容 Conda 分发的 PostgreSQL。

| 作品 | 交付内容 | 入口 |
| --- | --- | --- |
| 自动化回归 | pytest + httpx 验证 API，Playwright Chromium 验证 UI，独立 PostgreSQL 连接核对落库、账号隔离和测试残留 | [覆盖矩阵](qa_tests/COVERAGE.md) |
| 分页性能优化 | Locust 在隔离库中对照复合索引前后，结合 PostgreSQL 执行计划核对延迟、扫描行数和写入代价 | [性能报告](performance/REPORT.md) |
| CI 失败诊断 CLI | 读取合并或分项 JUnit，对比可比基线，归类新增、持续和恢复的失败，生成 Markdown 和 JSON | [CLI 文档](tools/qa_triage/README.md) |

```mermaid
flowchart LR
    QA["pytest · httpx · Playwright"] --> APP["FastAPI + React"]
    APP --> DB[("回归库 fastapi_qa")]
    QA --> DB
    QA --> JUNIT["JUnit、应用日志、浏览器证据"]
    JUNIT --> CLI["qa-triage"]
    HIST["历史 JUnit"] --> CLI
    CLI --> OUT["Markdown、JSON、CI 步骤摘要"]
    LOAD["Locust"] --> PERF["独立 FastAPI 实例"]
    PERF --> PERFDB[("性能库 app_perf")]
    LOAD --> REPORT["请求 CSV、SQL 执行计划、性能报告"]
    PERFDB --> REPORT
```

[五分钟演示](docs/DEMO.md) · [验收与证据](docs/ACCEPTANCE.md) · [简历候选描述](docs/RESUME.md) · [运行与基线约定](docs/conventions.md)

## Conda 环境和 VS Code

| 环境 | Python | 环境清单 | 用途 |
| --- | --- | --- | --- |
| `fastapi-qa314` | 3.14 | [environment.yml](environment.yml) | FastAPI、pytest、Playwright 和本地 PostgreSQL 18 |
| `fastapi-perf` | 3.13 | [performance/environment.yml](performance/environment.yml) | Locust、Psycopg、实验分析 |
| `qa-triage` | 3.14 | [tools/qa_triage/environment.yml](tools/qa_triage/environment.yml) | 诊断 CLI、CLI 测试和 CI 产物脱敏 |

有同名环境时复用。通过 `conda info --envs` 找到环境路径。在 VS Code 的命令面板执行 **Python: Select Interpreter**，按正在编辑的目录选择上述环境的 `python.exe`。仓库窗口通常选择 `fastapi-qa314`。为不同子项目打开独立窗口可分别绑定解释器。新建终端后用 `python -c "import sys; print(sys.executable)"` 核对。统一入口会自行选择相应 Conda 环境。

## 首次安装

在 Windows Anaconda PowerShell 中从仓库根目录执行。Python 和 PostgreSQL 来自 Conda，后端及回归 pip 依赖来自 PyPI，诊断 CLI 从仓库安装。前端通过 npm 取得 Bun，按仓库的 `bun.lock` 安装。

```powershell
conda env create -f environment.yml
conda install -n fastapi-qa314 --override-channels -c conda-forge postgresql=18 -y
conda run -n fastapi-qa314 python -m pip install ./backend -r requirements-qa.txt
conda run -n fastapi-qa314 python -m playwright install chromium
conda env create -f performance/environment.yml
conda env create -f tools/qa_triage/environment.yml
conda run -n qa-triage python -m pip install --no-deps --no-build-isolation -e tools/qa_triage

$qaRuntime = Join-Path $env:LOCALAPPDATA 'FastapiQa'
$env:npm_config_cache = Join-Path $qaRuntime 'npm-cache'
$env:npm_config_registry = 'https://registry.npmjs.org'
$env:BUN_INSTALL_CACHE_DIR = Join-Path $qaRuntime 'bun-cache'
$env:TEMP = Join-Path $qaRuntime 'tmp'
$env:TMP = $env:TEMP
New-Item -ItemType Directory -Force -Path $env:TEMP,$env:BUN_INSTALL_CACHE_DIR | Out-Null
npx.cmd --yes bun@1.3.14 install --frozen-lockfile --backend=copyfile --registry https://registry.npmjs.org
$env:VITE_API_URL = '/'
npx.cmd --yes bun@1.3.14 run --filter frontend build
```

## 一键入口

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 start
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 regression
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 triage
```

`start` 从 `.env.example` 初始化缺失的本地配置，启动 PostgreSQL 和 uvicorn，执行 Alembic 迁移与初始数据初始化。应用在 `http://127.0.0.1:8031/login`，API 文档在 `http://127.0.0.1:8031/docs`。PostgreSQL 监听 `127.0.0.1:55432`，数据目录为 `%LOCALAPPDATA%\FastapiQa\pgdata18`。服务日志位于 `.qa-runtime/`，每轮回归产物写入 `artifacts/runs/<run_id>/`。

`triage` 默认选择最新归档，使用 `-RunId <run_id>` 可指定一轮。它把 `triage.md` 和 `triage.json` 写回该轮目录。用 `regression -Drill` 可复现一次预期非零的 Chromium 失败，再用 `triage` 查阅结果。试用诊断 CLI 本身可运行以下测试。

```powershell
conda run --no-capture-output -n qa-triage python -m pytest tools/qa_triage/tests
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 status
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 stop
```

单独运行 pytest 时，用 `-m api` 或 `-m ui --browser chromium` 选择层次。`QA_BASE_URL` 可改变应用地址。数据库连接读取 `QA_DATABASE_URL`、`DATABASE_URL` 或本地 `.env`，应指向被测实例的回归库。用于验收时通过统一入口记录完整轮次。

## 项目 2 · FastAPI 分页性能优化

正式实验只在本地执行。固定夹具、独立数据库、同机资源和多轮窗口用于减少前后对照中的干扰。共享的 PR runner 会引入负载波动，并额外占用 PR 回归时间。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 perf
```

`perf` 准备隔离库 `app_perf`，启动 `127.0.0.1:8032`，顺序执行正确性检查、基线和索引压测、执行计划采集与汇总。回归和正式压测共用本地操作锁。结果写入 `performance/results/<run_id>/`。可用 `-PerfStep prepare`、`run` 分步运行，`-PerfStep analyze -PerfRunId <run_id>` 重算现有 CSV，`-PerfStep audit -PerfRunId <run_id>` 只读核对回归库。实验结束会恢复起始索引状态。`-PerfStep cleanup` 清理性能夹具，`-PerfStep stop` 停止性能应用。两套应用均无需使用时可用 `qa.ps1 stop` 停止共享 PostgreSQL。

## GitHub Actions

[回归工作流](.github/workflows/qa.yml) 在 PR、推送到 `main` 或手动触发时运行 API、Chromium 和 CLI 单元测试。诊断步骤用 `always()` 在测试失败后继续，将 Markdown 写入步骤摘要并留存脱敏产物。失败的测试步骤直接返回 pytest 退出码，作业仍为失败。

工作流使用 `contents: read` 检出代码，使用 `actions: read` 读取同工作流、同源仓库和分支的上次成功运行及其 JUnit。找不到可比基线时生成本轮摘要。上传范围和基线选择细节见 [运行与基线约定](docs/conventions.md)。

公开仓库的 `main` 分支已有两轮云端实测。[GitHub 仓库](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio)

- Run #1（提交 `5206807`，总耗时 `2m 20s`，`Failure`）通过 36 条 CLI 单测和 25 条回归，API 和 UI 的 pytest 退出码均为 0，数据库残留为 0。Job Summary 正常渲染，上传 `qa-diagnostics`（`2.22 KB`）。作业失败定位到 `bash -leo pipefail` 登录 shell 中的显式 `exit "$code"`，它触发了 Ubuntu `~/.bash_logout` 中的 `clear_console -q`，将退出码 0 覆写为 1。[FastAPI regression #1](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51748625890)
- Run #2（提交 `6aaa222`，总耗时 `2m 16s`，`regression` 作业 `2m 9s`，`Success`）改用 `(exit "$code")` 后云端全绿。Job Summary 显示“本次共 25 条，通过 25，失败 0，错误 0，跳过 0”和“首次分析（无基线），仅展示本轮摘要”。成功上传 `qa-diagnostics`（`2.21 KB`）和 `qa-baseline-junit`（`1.15 KB`）。[FastAPI regression #2](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51749779117)

Run #2 是首个成功运行，已在云端上传 `qa-baseline-junit`。使用 `actions: read` 跨运行下载该产物并进行基线对比，待后续运行记录核验（如 Run #3）。[本地验证与云端验收记录](docs/ACCEPTANCE.md)
