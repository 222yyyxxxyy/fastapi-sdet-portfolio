# FastAPI 自动化回归作品

被测系统来自 [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template/tree/7578e890e346fad139e34ce8900fd6b72ef7ccb1)（MIT）。本项目用 pytest、httpx 和 Playwright Python 对实际运行的 FastAPI、React 和 PostgreSQL 做回归测试。

本项目将上游 UUID 迁移改为使用 PostgreSQL 内置的 `gen_random_uuid()`，让 Conda 分发的 PostgreSQL 也能执行完整迁移。

| 测试层 | 覆盖范围 |
| --- | --- |
| API | 登录凭据和令牌身份、未登录访问、条目增删改查和归属校验、分页偏移与总数、`title` 和 `description` 的创建／更新长度边界 |
| PostgreSQL | 用独立只读连接核对条目增删改、长度校验失败后的状态、分页总数和每轮测试数据残留 |
| UI | 错误密码提示、未登录重定向、登录后创建／编辑／删除条目，刷新后与 API 及数据库核对 |

正常回归包含 20 条 API 和 5 条 Chromium 用例。每个用例按需注册独立账号，fixture 结束时按该用例的完整邮箱清理账号，PostgreSQL 级联删除关联条目。回归入口用本轮专属邮箱前缀统计残留，任何残留都会使回归失败。测试使用本地专用数据库 `fastapi_qa`。用例与风险的映射见 [覆盖矩阵](qa_tests/COVERAGE.md)。

## Windows 本地运行

从项目根目录执行。已有 `fastapi-qa314` 环境可直接复用。首次搭建时使用以下命令。Bun 使用模板的 `bun.lock`，Python 和 PostgreSQL 来自 Conda，应用和测试包通过目标环境的 pip 从 PyPI 安装。

```powershell
conda env create -f environment.yml
conda install -n fastapi-qa314 --override-channels -c conda-forge postgresql=18 -y
conda run -n fastapi-qa314 python -m pip install ./backend -r requirements-qa.txt
conda run -n fastapi-qa314 python -m playwright install chromium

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

### 统一入口

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 start
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 status
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 regression
```

`start` 在后台启动本地 PostgreSQL 和 uvicorn，并在启动应用前执行迁移和初始数据初始化。应用入口为 `http://127.0.0.1:8031/login`，API 文档为 `http://127.0.0.1:8031/docs`。本地演示账号见 `.env.example`。PostgreSQL 监听 `127.0.0.1:55432`，数据目录是 `%LOCALAPPDATA%\FastapiQa\pgdata18`。

运行日志位于 `.qa-runtime/`。每轮 JUnit、应用日志快照、运行元数据和 `residue.json` 写入 `artifacts/runs/<run_id>/`。UI 失败时该目录下的 `playwright/` 会保留截图和 `trace.zip`。编号和退出码见 [测试运行与诊断约定](docs/conventions.md)。

需要停止本项目服务时执行以下命令。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 stop
```

### 分项运行与故障演练

服务启动后，可直接按标记运行对应测试。

```powershell
conda run --no-capture-output -n fastapi-qa314 python -m pytest -m api
conda run --no-capture-output -n fastapi-qa314 python -m pytest -m ui --browser chromium --tracing=retain-on-failure --screenshot=only-on-failure
```

直接运行 pytest 时，默认测试地址为 `http://127.0.0.1:8031`，可用 `QA_BASE_URL` 覆盖。数据库连接取 `QA_DATABASE_URL`、`DATABASE_URL` 或根目录 `.env`，需与本地被测应用的 `fastapi_qa` 数据库一致。用统一入口运行可获得按轮次归档的结果和残留检查。

故障演练显式开启，默认 pytest 不收集演练用例。演练在条目页等待一个故意缺失的条目，预期 pytest 退出码为 `1`。在最新的 `artifacts/runs/*-drill/` 中可检视 `ui.xml`、失败截图、`trace.zip` 和 `residue.json`。随后运行正常回归验证恢复。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 regression -Drill
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 regression
```

## GitHub Actions

`.github/workflows/qa.yml` 在 PR、推送到 `main` 或手动触发时运行。Ubuntu runner 使用 Conda 安装 Python，单独启动 PostgreSQL 服务，构建 React、执行 Alembic 迁移，然后运行 API 和浏览器测试。每次运行上传 JUnit XML 和服务日志，浏览器失败时还会保留截图和 trace。

## 项目 2 · FastAPI 分页性能优化

Locust 压测普通账号的 `GET /api/v1/items/?limit=50`，交替测量 `skip=0` 和 `skip=40000`。实验使用 PostgreSQL 独立库 `app_perf` 和独立应用 `127.0.0.1:8032`，主账号有 50,000 条，干扰账号有 10,000 条。实验过程临时切换一个复合索引，完成后恢复本轮开始时的索引状态。实验记录、逐轮对照和执行计划见 [性能报告](performance/REPORT.md)。

完成上方后端环境准备并生成本地 `.env` 后，从仓库根目录执行。首次执行 `qa.ps1 start` 时会从 `.env.example` 创建该文件。`fastapi-perf` 所需包均来自 `conda-forge`。运行时避开其他负载，`qa.ps1` 使用同一把本地操作锁阻止回归与正式压测重叠。

```powershell
conda env create -f performance/environment.yml
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 perf
```

分步执行时，`prepare` 启动服务、升级隔离库、写入夹具并更新 PostgreSQL 统计信息。`run` 执行正确性检查、两组压测、执行计划、写入探针和汇总。`analyze` 从请求 CSV 重算汇总。`audit` 只读检查回归库是否残留性能夹具。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 perf -PerfStep prepare
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 perf -PerfStep run
$perfRunId = Read-Host '输入本轮运行编号'
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 perf -PerfStep analyze -PerfRunId $perfRunId
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 perf -PerfStep audit -PerfRunId $perfRunId
```

结果保存到 `performance/results/<run_id>/`，服务日志保存到 `.qa-runtime/perf-uvicorn.*.log`。`cleanup` 清除本实验的两个账号和关联条目。`stop` 停止性能应用，共享的 PostgreSQL 可在两个应用均无需使用时通过 `qa.ps1 stop` 停止。

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 perf -PerfStep status
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 perf -PerfStep cleanup
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 perf -PerfStep stop
```
