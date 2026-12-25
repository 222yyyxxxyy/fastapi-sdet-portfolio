# FastAPI 条目列表性能实验

## 被测路径与假设

普通账号在 [`read_items`](../backend/app/api/routes/items.py) 中先执行 `COUNT(*)`，再查询当前页。两条语句都用令牌对应的 `owner_id` 过滤。管理员走全表计数和全局时间排序，本次负载只使用普通账号。ORM 的查询语义如下，`$1` 为普通账号 UUID。

```sql
SELECT count(*) FROM item WHERE owner_id = $1;

SELECT title, description, id, created_at, owner_id
FROM item WHERE owner_id = $1
ORDER BY created_at DESC LIMIT $2 OFFSET $3;
```

[`Item` 模型](../backend/app/models.py) 将 `owner_id` 声明为外键。基线实际只有 `item_pkey`，按 `id` 建立唯一 B-tree。`ix_user_email` 在 `user` 表上，`created_at` 迁移只增加列。`ORDER BY created_at DESC` 使用 PostgreSQL 默认的空值位置，相同时间戳之间没有定义次序。见 [ORM 编译 SQL](results/20261225T062305726-local-perf/orm-sql.txt) 与 [基线索引](results/20261225T062305726-local-perf/baseline/indexes.json)。

初查中，浅页全表扫描后做 top-N 排序，深页还将排序数据写入临时文件。假设仅增加 `(owner_id, created_at DESC)` B-tree，两组列表计划都会使用索引顺序，深页仍需访问 `OFFSET + LIMIT` 个匹配项。精确 `COUNT` 可能改用 index-only scan，仍要扫描全部匹配项。预设 HTTP 判据为两种偏移的 P95 中位数降幅都超过各自基线三轮的 P95 极差，且错误率没有上升。假设及设置保存在 [运行元数据](results/20261225T062305726-local-perf/meta.json)。

## 实验条件

- Windows 11 专业版（Build 26200），AMD Ryzen 7 5800H，8 核 16 线程，内存 16,542,044,160 字节，约 15.41 GiB。负载机、应用和 PostgreSQL 共用本机。
- `fastapi-qa314` 运行 Python 3.14.11、FastAPI 0.168.4、Uvicorn 0.58.0（单 worker，关闭 access log）、SQLModel 0.0.51、SQLAlchemy 2.1.10、Alembic 1.20.1。PostgreSQL 18.7，`work_mem` 为 4,096 kB。`fastapi-perf` 运行 Python 3.13.18、Locust 2.47.0、gevent 26.9.0、Psycopg 3.3.11 与 requests 2.34.2，来自 `conda-forge`。完整版本与设置见 [运行元数据](results/20261225T062305726-local-perf/meta.json)。
- 连接隔离库 `127.0.0.1:55432/app_perf`，应用为 `127.0.0.1:8032`。固定主账号 50,000 条，固定干扰账号 10,000 条。每 6 条插入一条干扰记录，描述固定为 80 字符，所有条目的时间戳间隔 1 秒。正式实验前对夹具做 `VACUUM (ANALYZE)`，随后两组使用同一批数据。每组测量前登录和校验分页，在窗口外完成。数据源见 [夹具脚本](dataset.py) 和 [基线校验](results/20261225T062305726-local-perf/baseline/correctness.json)。
- 4 个并发 Locust 用户，无思考时间，每轮预热 8 秒、采样 18 秒。每种配置按浅、深顺序交替各跑 3 轮，浅页 `skip=0`，深页 `skip=40000`，`limit=50`。并发上限为 8，连接超时 2 秒，读取超时 5 秒。预热和采样各自累计 20 个响应后，错误率超过 2% 即停止该轮与后续轮次，阶段结束仍检查错误率。与 API/UI 回归在不同时间运行。
- CSV 保存采样窗口内发出并完成的每个请求。P50、P95、P99 用成功请求的最近秩计算，RPS 为含失败的请求数除以窗口秒数，错误率为失败请求数除以总请求数。对照值是各指标的轮次中位数，差值为加索引后减基线。CSV 字段和重算入口见 [实验脚本](experiment.py)。

## SQL 执行计划

每个单元格给出单次 `EXPLAIN (ANALYZE, BUFFERS)` 的实际结果。扫描行数取扫描节点，缓冲区取执行树根节点，执行耗时取原文的 `Execution Time`。`COUNT` 不依赖偏移，按每个偏移各采一份以保留当时的缓存状态。

| 查询 | 基线 | 加索引后 | 执行耗时差（ms） | 原文 |
| --- | --- | --- | ---: | --- |
| 浅页列表 | 顺扫 60,000 行，过滤 10,000 行。top-N heapsort，51 kB。共享块命中 1,271。23.272 ms | Index Scan 50 行。无显式排序。共享块命中 2、读取 3。0.120 ms | −23.152 | [基线](results/20261225T062305726-local-perf/baseline/shallow-list.explain.txt)、[加索引](results/20261225T062305726-local-perf/indexed/shallow-list.explain.txt) |
| 深页列表 | 顺扫 60,000 行，过滤 10,000 行。external merge，7,488 kB。共享块命中 1,268、临时块读取 792／写入 939。51.651 ms | Index Scan 40,050 行。无显式排序。共享块命中 1,223。12.945 ms | −38.706 | [基线](results/20261225T062305726-local-perf/baseline/deep-list.explain.txt)、[加索引](results/20261225T062305726-local-perf/indexed/deep-list.explain.txt) |
| 浅页 COUNT | 顺扫 60,000 行，过滤 10,000 行。共享块命中 1,268。8.269 ms | Index Only Scan 50,000 条。Heap Fetches 0。共享块命中 4、读取 246。9.987 ms | +1.718 | [基线](results/20261225T062305726-local-perf/baseline/shallow-count.explain.txt)、[加索引](results/20261225T062305726-local-perf/indexed/shallow-count.explain.txt) |
| 深页 COUNT | 顺扫 60,000 行，过滤 10,000 行。共享块命中 1,268。8.020 ms | Index Only Scan 50,000 条。Heap Fetches 0。共享块命中 250。6.286 ms | −1.734 | [基线](results/20261225T062305726-local-perf/baseline/deep-count.explain.txt)、[加索引](results/20261225T062305726-local-perf/indexed/deep-count.explain.txt) |

复合索引提供了单账号所需的时间顺序。深页避开了临时文件排序，但仍由索引扫描交付 40,050 行给 `Limit`，因此偏移增大仍会增加工作。两次 `COUNT` 都遍历了 50,000 个匹配索引项。浅页那次采集有 246 个共享块读取且耗时上升，深页那次采集全命中且耗时下降。共享块读取可能由操作系统缓存满足，单次计划不支持断言 `COUNT` 延迟总会下降。

## HTTP 压测结果

完成 12 轮，正式运行耗时约 5 分 41 秒，采样共 20,724 次请求、0 次失败。时长取 [运行元数据](results/20261225T062305726-local-perf/meta.json) 的起止时间。下表展示各指标的轮次中位数，样本数为三轮总和。差值复算见 [comparison.csv](results/20261225T062305726-local-perf/comparison.csv)，范围见 [groups.csv](results/20261225T062305726-local-perf/groups.csv)。

| 场景 | 样本数（基线 → 加索引） | P50 ms（差值） | P95 ms（差值） | P99 ms（差值） | RPS（差值） | 错误率（差值） |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 浅页 | 4,045 → 8,460 | 52.78 → 24.27（−28.51） | 62.70 → 32.49（−30.20） | 67.01 → 37.54（−29.47） | 75.00 → 158.56（+83.56） | 0% → 0%（0 个百分点） |
| 深页 | 2,020 → 6,199 | 103.77 → 33.55（−70.22） | 128.02 → 40.98（−87.04） | 135.38 → 45.37（−90.01） | 37.50 → 117.11（+79.61） | 0% → 0%（0 个百分点） |

浅页基线 P95 极差为 0.48 ms，深页为 18.88 ms。降幅分别为 30.20 ms 和 87.04 ms，均超过预设门槛。加索引后的浅页 P95 波动为 28.80–35.70 ms，深页为 39.64–46.58 ms。两组加索引后的最慢 P95 分别低于各自基线最快的一轮。见 [请求 CSV 与窗口元数据](results/20261225T062305726-local-perf/) 和 [逐轮汇总](results/20261225T062305726-local-perf/rounds.csv)。

| 状态 | 轮次 | 场景 | 样本数 | P50 ms | P95 ms | P99 ms | RPS | 错误率 |
| --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 基线 | 1 | 浅页 | 1,350 | 52.78 | 62.70 | 68.52 | 75.00 | 0% |
| 基线 | 1 | 深页 | 647 | 108.22 | 136.28 | 146.27 | 35.94 | 0% |
| 基线 | 2 | 浅页 | 1,344 | 52.82 | 63.04 | 67.01 | 74.67 | 0% |
| 基线 | 2 | 深页 | 698 | 101.54 | 117.41 | 135.38 | 38.78 | 0% |
| 基线 | 3 | 浅页 | 1,351 | 52.48 | 62.56 | 66.90 | 75.06 | 0% |
| 基线 | 3 | 深页 | 675 | 103.77 | 128.02 | 133.98 | 37.50 | 0% |
| 加索引 | 1 | 浅页 | 2,580 | 26.94 | 35.70 | 41.20 | 143.33 | 0% |
| 加索引 | 1 | 深页 | 1,922 | 36.47 | 46.58 | 51.50 | 106.78 | 0% |
| 加索引 | 2 | 浅页 | 2,854 | 24.27 | 32.49 | 37.54 | 158.56 | 0% |
| 加索引 | 2 | 深页 | 2,169 | 32.69 | 39.64 | 42.86 | 120.50 | 0% |
| 加索引 | 3 | 浅页 | 3,026 | 23.32 | 28.80 | 32.35 | 168.11 | 0% |
| 加索引 | 3 | 深页 | 2,108 | 33.55 | 40.98 | 45.37 | 117.11 | 0% |

## 写入和存储代价

读压测全部完成后，交替构造两种同样含 60,000 条的独立探针表，保留原主键和账号外键。每次用 `EXPLAIN (ANALYZE, BUFFERS, WAL)` 测一条插入 5,000 行的语句，采集结束后回滚整个探针事务。建表、复制、回滚和提交落盘耗时均在测量范围外。WAL 数取执行计划所报告的 INSERT 节点值。

| 状态 | 三轮执行时间（ms） | 中位数（ms） | 每轮 INSERT WAL（字节） | 原文 |
| --- | --- | ---: | ---: | --- |
| 基线 | 58.235 / 58.570 / 59.823 | 58.570 | 1,362,968 | [第 1 轮](results/20261225T062305726-local-perf/baseline/insert-01.explain.txt)、[第 2 轮](results/20261225T062305726-local-perf/baseline/insert-02.explain.txt)、[第 3 轮](results/20261225T062305726-local-perf/baseline/insert-03.explain.txt) |
| 加索引 | 73.578 / 74.238 / 68.902 | 73.578 | 1,933,584 | [第 1 轮](results/20261225T062305726-local-perf/indexed/insert-01.explain.txt)、[第 2 轮](results/20261225T062305726-local-perf/indexed/insert-02.explain.txt)、[第 3 轮](results/20261225T062305726-local-perf/indexed/insert-03.explain.txt) |

同一探针的执行时间中位数增加 15.008 ms，INSERT 节点每轮多记录 570,616 字节 WAL。复合索引占 2,457,600 字节，`item` 的索引总大小从 1,900,544 增至 4,358,144 字节。表堆两次均为 10,387,456 字节。磁盘量来自 [基线关系大小](results/20261225T062305726-local-perf/baseline/relation-sizes.json) 和 [加索引关系大小](results/20261225T062305726-local-perf/indexed/relation-sizes.json)。

## 结论与局限

保留 `(owner_id, created_at DESC)` 复合索引，使用 [Alembic 迁移](../backend/app/alembic/versions/4870d2afcb19_index_items_by_owner_and_creation_time.py) 管理创建与移除。本机两种偏移的 HTTP P95 改善均超过基线波动，执行计划显示列表排序消失。保留索引需支付额外存储、WAL 和写入时间。迁移使用普通事务内建索引，构建时会与同表写入互斥。

同机闭环负载反映这套环境和数据分布，不能据此外推其他机器、用户占比或并发。两个配置按基线、加索引顺序执行，存在时间顺序和共享资源的影响。数据使用唯一非空时间戳，查询对空值与同时间戳的处理仍以现有 SQL 为准。精确计数与 `OFFSET` 都保留线性工作量。写入探针是数据库批量语句，未覆盖 HTTP 写入路径、并发读写、持久化提交和长时间索引维护。

## 正确性、迁移和复现

- 基线与加索引阶段的主账号两种偏移均返回 50 条，返回 ID 与数据库有序分页一致，`count` 均为 50,000。干扰账号的浅页也返回 50 条、`count` 为 10,000。主账号按 ID 访问干扰账号条目返回 403。见 [基线校验](results/20261225T062305726-local-perf/baseline/correctness.json) 和 [加索引校验](results/20261225T062305726-local-perf/indexed/correctness.json)。
- 实验退出后恢复了起始索引清单。随后在 `app_perf` 执行 Alembic 升级、降级、再次升级，每一步核对数据库版本、索引和页面。演练 `cleanup` 后已重建夹具，并复核了两个数据库的最终迁移版本和性能应用返回。首次 `alembic check` 报告比较元数据会生成删除索引的操作，将该索引注册到 Alembic 环境后，两库检查均通过。见 [实验结束索引](results/20261225T062305726-local-perf/indexes-after-experiment.json)、[首次升级](results/20261225T062305726-local-perf/migration-first-upgrade.json)、[降级](results/20261225T062305726-local-perf/migration-downgrade.json)、[再次升级](results/20261225T062305726-local-perf/migration-restored.json)、[迁移检查日志](results/20261225T062305726-local-perf/schema-check.log) 和 [最终检查](results/20261225T062305726-local-perf/live-final.json)。
- `scripts/qa.ps1 regression` 在回归库升级后退出 0。API 20 条通过（JUnit 5.189 秒），Chromium 5 条通过（JUnit 9.573 秒），均无失败、错误或跳过。回归残留账号和条目均为 0。回归库三次只读快照均有 1 个账号、0 条条目，性能夹具账号和条目均为 0。见 [回归摘要](results/20261225T062305726-local-perf/regression-proof.json)、[实验前](results/20261225T062305726-local-perf/qa-before.json)、[实验后](results/20261225T062305726-local-perf/qa-after-experiment.json) 和 [回归后](results/20261225T062305726-local-perf/qa-audit.json)。
- 错误率联锁另用无效令牌验证，预热累计 20 个请求且全部失败后退出，正式窗口计入 0 个请求。先前一次正式运行尝试因 API 和数据库的时区文本不同在前置校验退出，未开始压测。校验改为比较带时区的时间值后重跑。见 [联锁验证](results/20261225T062305726-local-perf/safety-smoke.json) 和 [前置校验失败摘要](results/20261225T062305726-local-perf/preflight-attempt.json)。

从仓库根目录用 `scripts/qa.ps1 perf` 复现。对已有批次使用 `scripts/qa.ps1 perf -PerfStep analyze -PerfRunId 20261225T062305726-local-perf` 从逐请求 CSV 和窗口元数据重算。其余分步命令见 [项目 2 本地运行](../README.md#项目-2--fastapi-分页性能优化)。
