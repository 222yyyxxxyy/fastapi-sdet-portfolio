# Python 测试开发作品集

三个项目以同一个 FastAPI、React 和 PostgreSQL 应用为被测系统，分别交付回归测试、分页性能实验和 JUnit 失败诊断。应用源自 [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template/tree/7578e890e346fad139e34ce8900fd6b72ef7ccb1)，保留 [MIT 许可和署名](LICENSE)。

本地被测版本的 UUID 迁移使用 PostgreSQL 内置的 `gen_random_uuid()`，兼容 Conda 分发的 PostgreSQL。

| 作品 | 交付内容 | 入口 |
| --- | --- | --- |
| 自动化回归 | pytest + httpx 验证 API，Playwright Chromium 验证 UI，PostgreSQL 核对落库与残留，Allure 展示结果、失败分类、附件和趋势 | [覆盖矩阵](qa_tests/COVERAGE.md) |
| 分页性能优化 | Locust 在隔离库中对照复合索引前后，结合 PostgreSQL 执行计划核对延迟、扫描行数和写入代价 | [性能报告](performance/REPORT.md) |
| CI 产物脱敏与增量门禁 | `qa_ci_artifacts.py` 脱敏归档，`qa-triage` 对比同分支成功基线，在 Step Summary 展示新增失败、持续失败和恢复 | [CLI 文档](tools/qa_triage/README.md) |

```mermaid
flowchart LR
    QA["pytest · httpx · Playwright"] --> APP["FastAPI + React"]
    APP --> DB[("回归库 fastapi_qa")]
    QA --> DB
    QA --> RAW["JUnit、Allure 原始结果、日志和 Playwright 证据"]
    RAW --> SANITIZE["CI 上传前脱敏"]
    SANITIZE --> ALLURE["Allure HTML、分类、附件与历史趋势"]
    SANITIZE --> CLI["qa-triage · 脱敏 JUnit 对比"]
    HIST["同分支成功基线"] --> CLI
    HIST --> ALLURE
    CLI --> OUT["CI Step Summary 和新增失败门禁"]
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

本地报告需要 Java 和便携版 Allure 2.34.1。本项目用 OpenJDK 17.0.15 验证。`allure-pytest==2.15.3` 随 [回归依赖](requirements-qa.txt) 通过目标 Conda 环境内的 pip 安装，本次本机使用已有的阿里云 PyPI 镜像配置。Allure CLI 来自 Maven Central。下载后核对了 Maven Central 发布的 SHA-1 `e120a5b146882a4bef414f9a4aa546177b6f3427`，本地安装命令和 CI 使用同一固定 SHA-256。 [Allure 2.34.1 发布页](https://github.com/allure-framework/allure2/releases/tag/2.34.1) · [官方归档校验](https://repo.maven.apache.org/maven2/io/qameta/allure/allure-commandline/2.34.1/allure-commandline-2.34.1.zip.sha1)

```powershell
java -version
$qaTools = Join-Path $env:LOCALAPPDATA 'FastapiQa/tools'
$archive = Join-Path $qaTools 'allure-commandline-2.34.1.zip'
$source = 'https://repo.maven.apache.org/maven2/io/qameta/allure/allure-commandline/2.34.1/allure-commandline-2.34.1.zip'
New-Item -ItemType Directory -Path $qaTools -Force | Out-Null
Invoke-WebRequest -UseBasicParsing -Uri $source -OutFile $archive
if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne '6eb2e037604744d4ba1f9cad3676cf286974aca48f7839d9b2f7688e1efd79f2') {
    throw 'Allure CLI SHA-256 校验失败'
}
Expand-Archive -LiteralPath $archive -DestinationPath $qaTools
& (Join-Path $qaTools 'allure-2.34.1/bin/allure.bat') --version
```

## 一键入口

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 start
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 regression
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 triage
```

`start` 从 `.env.example` 初始化缺失的本地配置，启动 PostgreSQL 和 uvicorn，执行 Alembic 迁移与初始数据初始化。应用在 `http://127.0.0.1:8031/login`，API 文档在 `http://127.0.0.1:8031/docs`。PostgreSQL 监听 `127.0.0.1:55432`，数据目录为 `%LOCALAPPDATA%\FastapiQa\pgdata18`。服务日志位于 `.qa-runtime/`，每轮回归产物写入 `artifacts/runs/<run_id>/`。

`regression` 写出 JUnit 和 `allure-results/`，并从最近一次可比的同套件运行继承历史，在失败时也生成 `allure-report/`。用 `regression -Drill` 可复现一次退出 `1` 的 Chromium 断言失败。建议用 Allure 打开报告查看失败分类、截图和趋势。

```powershell
$run = Get-ChildItem artifacts/runs -Directory | Sort-Object Name -Descending | Select-Object -First 1
& (Join-Path $env:LOCALAPPDATA 'FastapiQa/tools/allure-2.34.1/bin/allure.bat') open (Join-Path $run.FullName 'allure-report')
```

`triage` 默认选择最新归档，使用 `-RunId <run_id>` 可指定一轮。它把 JUnit 增量摘要 `triage.md` 和 `triage.json` 写回该轮目录。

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

[回归工作流](.github/workflows/qa.yml) 在 PR、推送到 `main` 或手动触发时运行 API、Chromium 和 CLI 单元测试。`qa_ci_artifacts.py` 先脱敏 JUnit、Allure 结果、日志和浏览器证据，再从脱敏结果生成 `allure-report`，并上传 `qa-diagnostics`。Allure 负责展示、分类、附件与趋势。

`qa-triage` 是仓库内的增量摘要和门禁。它把新增失败、持续失败、恢复写入 GitHub Step Summary。有可比基线时使用 `--fail-on-new-failure`，找不到基线时展示本轮摘要。成功运行上传 `qa-baseline`，下一轮用 `actions: read` 下载同源仓库、同分支的成功基线，复用其中的 JUnit 和 Allure 历史。报告生成和上传在测试失败后继续执行，测试步骤保留 pytest 的退出码。 [运行与基线约定](docs/conventions.md)

公开仓库的 `main` 分支保留了退出码缺陷定位、修复和 Allure 接入后的云端记录。[GitHub 仓库](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio)

- Run #1（提交 `5206807`，总耗时 `2m 20s`，`Failure`）通过 36 条 CLI 单测和 25 条回归，API 和 UI 的 pytest 退出码均为 0，数据库残留为 0。Job Summary 正常渲染，上传 `qa-diagnostics`（`2.22 KB`）。作业失败定位到 `bash -leo pipefail` 登录 shell 中的显式 `exit "$code"`，它触发了 Ubuntu `~/.bash_logout` 中的 `clear_console -q`，将退出码 0 覆写为 1。[FastAPI regression #1](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51748625890)
- Run #2（提交 `6aaa222`，总耗时 `2m 16s`，`regression` 作业 `2m 9s`，`Success`）改用 `(exit "$code")` 后云端全绿。Job Summary 显示“本次共 25 条，通过 25，失败 0，错误 0，跳过 0”和“首次分析（无基线），仅展示本轮摘要”。成功上传 `qa-diagnostics`（`2.21 KB`）和 `qa-baseline-junit`（`1.15 KB`）。[FastAPI regression #2](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51749779117)

- **Allure 报告生成与上传通过。** Run #4 由提交 `497e006` 推送至 `main` 触发，总耗时 `2m 4s`，`regression` 作业 `1m 58s`，状态 `Success`，0 错误。校验 SHA-256 后安装 Allure `2.34.1`，36 条 CLI 单测与 25 条回归（20 API、5 Chromium UI）全过，数据库残留 0。由脱敏结果生成 HTML 并上传 `allure-report`（`1010 KB`）、`qa-baseline`（`3.41 KB`，含 JUnit 和 Allure `history/`）、`qa-diagnostics`（`2.43 KB`）。Run #3 使用旧产物名 `qa-baseline-junit`，因此本轮摘要记录 25 条通过、无可比基线。[FastAPI regression #4](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51767843437)
- **同分支基线与 Allure 历史继承通过。** Run #5 在 `main` 手动触发同一提交，总耗时 `2m 8s`，`regression` 作业 `2m 1s`，状态 `Success`，0 错误。从 Run #4 下载 `qa-baseline`，继承 JUnit 和 Allure 历史并生成报告。Job Summary 显示 25 条回归全过，新增失败、持续失败和恢复均为 0。上传 `allure-report`（`1010 KB`）、`qa-baseline`（`3.94 KB`）和 `qa-diagnostics`（`2.44 KB`）。[FastAPI regression #5](https://github.com/222yyyxxxyy/fastapi-sdet-portfolio/actions/runs/51768337594)

[本地验证与云端验收记录](docs/ACCEPTANCE.md)
