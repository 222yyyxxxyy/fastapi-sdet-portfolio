# FastAPI 自动化回归作品

被测系统来自 [Full Stack FastAPI Template](https://github.com/fastapi/full-stack-fastapi-template/tree/7578e890e346fad139e34ce8900fd6b72ef7ccb1)（MIT）。本项目用 pytest、httpx 和 Playwright Python 对实际运行的 FastAPI、React 和 PostgreSQL 做回归测试。

本项目将上游 UUID 迁移改为使用 PostgreSQL 内置的 `gen_random_uuid()`，让 Conda 分发的 PostgreSQL 也能执行完整迁移。

| 测试层 | 覆盖范围 |
| --- | --- |
| API | 登录凭据和令牌身份、未登录访问、条目字段边界、条目不存在和账户间的归属验证 |
| PostgreSQL | 用独立只读连接检查创建、更新和删除是否真正落库 |
| UI | 错误密码提示、登录后创建条目并刷新确认保存、未登录打开条目页时重定向 |

每个测试按需注册独立用户，用例结束后通过 API 删除账号及其条目。请用专用的本地测试数据库运行。

## Windows 本地运行

从项目根目录执行。Bun 使用模板的 `bun.lock`，Python 运行时来自 Conda，应用和测试包通过目标环境的 pip 从 PyPI 安装。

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

if (!(Test-Path .env)) { Copy-Item .env.example .env }
conda run --no-capture-output -n fastapi-qa314 powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa-postgres.ps1

Push-Location backend
conda run --no-capture-output -n fastapi-qa314 python -m alembic upgrade head
conda run --no-capture-output -n fastapi-qa314 python -m app.initial_data
conda run --no-capture-output -n fastapi-qa314 python -m uvicorn app.main:app --host 127.0.0.1 --port 8031
Pop-Location
```

应用入口是 [http://127.0.0.1:8031/login](http://127.0.0.1:8031/login)，API 文档在 [http://127.0.0.1:8031/docs](http://127.0.0.1:8031/docs)。本地演示账号见 `.env.example`。PostgreSQL 监听 `127.0.0.1:55432`，数据目录是 `%LOCALAPPDATA%\FastapiQa\pgdata18`。停止应用用 Ctrl+C，停止这个数据库用 `conda run -n fastapi-qa314 powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa-postgres.ps1 -Stop`。

在另一终端从根目录运行测试。

```powershell
conda run --no-capture-output -n fastapi-qa314 python -m pytest -m api --junitxml=artifacts/api.xml
conda run --no-capture-output -n fastapi-qa314 python -m pytest -m ui --junitxml=artifacts/ui.xml --output=artifacts/playwright --tracing=retain-on-failure --screenshot=only-on-failure
```

默认测试地址为 `http://127.0.0.1:8031`，可用 `QA_BASE_URL` 覆盖。数据库断言使用 `QA_DATABASE_URL`、`DATABASE_URL` 或根目录 `.env` 中的连接串，需指向被测应用使用的数据库。

### 统一入口

按上面的步骤准备 Conda 环境、Chromium 和前端构建，然后在项目根目录运行：

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 start
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 status
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 regression
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/qa.ps1 stop
```

`start` 在后台启动本地 PostgreSQL 和 uvicorn，并在启动应用前执行迁移和初始数据初始化。已按上文手工启动的 uvicorn 可先用原终端的 Ctrl+C 停止，再交给统一入口管理。运行日志位于 `.qa-runtime/`，回归结果写入 `artifacts/runs/<run_id>/`。统一入口使用本地 QA 应用及其数据库。编号、报告和退出码见 [测试运行与诊断约定](docs/conventions.md)。

## GitHub Actions

`.github/workflows/qa.yml` 在 PR、推送到 `main` 或手动触发时运行。Ubuntu runner 使用 Conda 安装 Python，单独启动 PostgreSQL 服务，构建 React、执行 Alembic 迁移，然后运行 API 和浏览器测试。每次运行上传 JUnit XML 和服务日志，浏览器失败时还会保留截图和 trace。
