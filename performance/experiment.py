import argparse
import csv
import json
import math
import re
import subprocess
import sys
from datetime import UTC, datetime
from pathlib import Path
from statistics import median

from performance.dataset import (
    BASE_URL, COUNT_SQL, DATABASE, ERROR_LIMIT, ERROR_MIN_REQUESTS, INDEX, INDEX_COLUMNS,
    LIMIT, LIST_SQL, MAX_USERS, PRIMARY, SCENARIOS, TIMEOUT, audit_qa, cleanup, connect_perf,
    init_database, preflight, seed,
)


ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "performance" / "results"
RUN_ID = re.compile(r"\d{8}T\d{9}-local-perf")
CONFIG = {"users": 4, "warmup_seconds": 8, "sample_seconds": 18}
REPETITIONS = 3
PHASES = ("baseline", "indexed")
WRITE_ROWS = 5_000
EXPECTED_INDEX = f"CREATE INDEX {INDEX} ON public.item USING btree {INDEX_COLUMNS}"


def save_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def setup_metadata(run_id):
    machine = subprocess.check_output([
        "powershell.exe", "-NoProfile", "-Command",
        "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false); "
        "$cpu = Get-CimInstance Win32_Processor; $os = Get-CimInstance Win32_OperatingSystem; "
        "@{cpu=$cpu.Name; cores=$cpu.NumberOfCores; logical_processors=$cpu.NumberOfLogicalProcessors; "
        "memory_bytes=(Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory; "
        "os=$os.Caption; os_version=$os.Version; os_build=$os.BuildNumber} | ConvertTo-Json -Compress",
    ], encoding="utf-8")
    backend = json.loads((ROOT / ".qa-runtime" / "perf-backend.json").read_text(encoding="utf-8"))
    packages = []
    for path in sorted((Path(sys.prefix) / "conda-meta").glob("*.json")):
        record = json.loads(path.read_text(encoding="utf-8"))
        packages.append({key: record[key] for key in ("name", "version", "build", "channel")})
    with connect_perf() as conn:
        pg_version = conn.execute("SELECT version()").fetchone()[0]
        pg_settings = dict(conn.execute("""SELECT name, setting || COALESCE(unit, '') FROM pg_settings
            WHERE name IN ('shared_buffers', 'work_mem', 'effective_cache_size', 'random_page_cost',
                           'max_parallel_workers_per_gather', 'plan_cache_mode', 'jit', 'track_io_timing',
                           'autovacuum', 'synchronous_commit', 'fsync') ORDER BY name"""))
        pg_revision = conn.execute("SELECT version_num FROM public.alembic_version").fetchone()[0]
    return {
        "run_id": run_id, "started_at": datetime.now(UTC).isoformat(), "status": "running",
        "git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
        "working_tree_dirty": bool(subprocess.check_output(["git", "status", "--porcelain"])),
        "machine": json.loads(machine), "backend": backend, "load_python": sys.version,
        "load_packages": packages, "postgres": pg_version, "postgres_settings": pg_settings,
        "alembic_revision_at_start": pg_revision, "database": DATABASE, "base_url": BASE_URL,
        "load": {**CONFIG, "max_users": MAX_USERS, "spawn_rate": CONFIG["users"],
                 "connect_timeout_seconds": TIMEOUT[0], "read_timeout_seconds": TIMEOUT[1],
                 "abort_error_rate": ERROR_LIMIT, "abort_min_requests": ERROR_MIN_REQUESTS,
                 "limit": LIMIT, "scenarios": SCENARIOS, "rounds_per_scenario": REPETITIONS},
        "write_rows_per_trial": WRITE_ROWS,
        "hypothesis": {
            "change": EXPECTED_INDEX,
            "list": "Both offsets use the ordered index without an explicit sort. The deep scan still visits OFFSET + LIMIT entries.",
            "count": "The index may enable an index-only scan. An exact count still visits all matching entries.",
            "http": "For each offset the median decrease in P95 exceeds the baseline P95 range, with no increase in errors.",
        },
    }


def indexes(conn):
    return dict(conn.execute("""SELECT indexname, indexdef FROM pg_indexes
        WHERE schemaname = 'public' AND tablename = 'item' ORDER BY indexname"""))


def set_index(enabled):
    with connect_perf() as conn:
        current = indexes(conn).get(INDEX)
        if current is not None and current != EXPECTED_INDEX:
            raise RuntimeError(f"同名索引定义不匹配: {current}")
        if enabled and current is None:
            conn.execute(EXPECTED_INDEX)
        if not enabled and current is not None:
            conn.execute(f"DROP INDEX public.{INDEX}")


def explain(conn, query, params=(), *, wal=False):
    options = "ANALYZE, BUFFERS, WAL" if wal else "ANALYZE, BUFFERS"
    return "\n".join(row[0] for row in conn.execute(f"EXPLAIN ({options}) {query}", params)) + "\n"


def capture_plans(destination):
    with connect_perf() as conn:
        current = indexes(conn)
        save_json(destination / "indexes.json", current)
        save_json(destination / "relation-sizes.json", dict(conn.execute("""
            SELECT 'item_heap_bytes', pg_relation_size('public.item')
            UNION ALL SELECT 'item_indexes_bytes', pg_indexes_size('public.item')
            UNION ALL SELECT indexrelid::regclass::text, pg_relation_size(indexrelid)
                      FROM pg_index WHERE indrelid = 'public.item'::regclass
        """)))
        for scenario, offset in SCENARIOS.items():
            for label, query, params in (
                ("list", LIST_SQL, (PRIMARY[0], LIMIT, offset)),
                ("count", COUNT_SQL, (PRIMARY[0],)),
            ):
                plan = explain(conn, query, params)
                (destination / f"{scenario}-{label}.explain.txt").write_text(plan, encoding="utf-8")


def write_probes(destination):
    for attempt in range(1, REPETITIONS + 1):
        for phase in PHASES:
            with connect_perf() as conn:
                conn.execute("""CREATE TABLE public.perf_write_probe
                    (LIKE public.item INCLUDING CONSTRAINTS INCLUDING DEFAULTS)""")
                conn.execute("""ALTER TABLE public.perf_write_probe ADD PRIMARY KEY (id),
                    ADD FOREIGN KEY (owner_id) REFERENCES public."user"(id) ON DELETE CASCADE""")
                if phase == "indexed":
                    conn.execute(f"CREATE INDEX ON public.perf_write_probe {INDEX_COLUMNS}")
                conn.execute("""INSERT INTO public.perf_write_probe
                    SELECT * FROM public.item ORDER BY created_at""")
                output = explain(conn, """INSERT INTO public.perf_write_probe
                    (id, title, description, owner_id, created_at)
                    SELECT ('30000000-0000-4000-8000-' || lpad(seq::text, 12, '0'))::uuid,
                           'perf-write-' || seq, repeat('x', 80), %s,
                           TIMESTAMPTZ '2025-02-01 00:00:00+00' + seq * INTERVAL '1 second'
                    FROM generate_series(1, %s) AS data(seq)""", (PRIMARY[0], WRITE_ROWS), wal=True)
                conn.rollback()
            (destination / phase / f"insert-{attempt:02}.explain.txt").write_text(output, encoding="utf-8")


def run_phase(destination):
    headers, checks = preflight()
    save_json(destination / "correctness.json", checks)
    for repetition in range(1, REPETITIONS + 1):
        for scenario in SCENARIOS:
            label = f"round-{repetition:02}-{scenario}"
            print(f"{destination.name}/{label}", flush=True)
            status = subprocess.run([sys.executable, "-m", "performance.load_round"], input=json.dumps({
                **CONFIG, "scenario": scenario, "headers": headers, "destination": str(destination / label),
            }), encoding="utf-8", timeout=CONFIG["warmup_seconds"] + CONFIG["sample_seconds"] + 30)
            if status.returncode:
                raise RuntimeError(f"Locust 失败或提前停止: {destination.name}/{label}")


def run_experiment():
    run_id = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%f")[:-3] + "-local-perf"
    destination = RESULTS / run_id
    for phase in PHASES:
        (destination / phase).mkdir(parents=True)
    print(f"Run: performance/results/{run_id}", flush=True)
    meta = setup_metadata(run_id)
    save_json(destination / "meta.json", meta)
    save_json(destination / "qa-before.json", audit_qa())
    with connect_perf() as conn:
        original = indexes(conn)
    if INDEX in original and original[INDEX] != EXPECTED_INDEX:
        raise RuntimeError(f"同名索引定义不匹配: {original[INDEX]}")
    save_json(destination / "indexes-before-experiment.json", original)
    try:
        set_index(False)
        baseline = destination / "baseline"
        capture_plans(baseline)
        run_phase(baseline)
        set_index(True)
        indexed = destination / "indexed"
        capture_plans(indexed)
        run_phase(indexed)
        write_probes(destination)
        analyze(destination)
        meta["status"] = "complete"
    except BaseException as error:
        meta.update(status="failed", error=str(error))
        raise
    finally:
        try:
            set_index(INDEX in original)
            save_json(destination / "qa-after-experiment.json", audit_qa())
            with connect_perf() as conn:
                save_json(destination / "indexes-after-experiment.json", indexes(conn))
        except BaseException as error:
            meta.update(status="failed", teardown_error=str(error))
            raise
        finally:
            meta["finished_at"] = datetime.now(UTC).isoformat()
            save_json(destination / "meta.json", meta)


def summarize_round(csv_path):
    with csv_path.open(encoding="utf-8", newline="") as source:
        samples = list(csv.DictReader(source))
    meta = json.loads(csv_path.with_suffix(".json").read_text(encoding="utf-8"))
    times = sorted(float(row["response_ms"]) for row in samples if not row["error"])
    errors = len(samples) - len(times)
    seconds = meta["sample_seconds"]
    if meta["requests"] != len(samples) or meta["errors"] != errors:
        raise ValueError(f"CSV 与采样元数据不一致: {csv_path}")
    return {
        "phase": csv_path.parent.name, "round": int(csv_path.stem.split("-")[1]),
        "scenario": meta["scenario"], "skip": meta["skip"], "users": meta["users"],
        "aborted": meta["aborted"], "requests": len(samples), "errors": errors,
        "seconds": seconds, "rps": len(samples) / seconds if seconds else None,
        "error_pct": 100 * errors / len(samples) if samples else None,
        **{f"p{p}_ms": times[math.ceil(p / 100 * len(times)) - 1] if times else None for p in (50, 95, 99)},
    }


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)


def analyze(destination):
    rounds = [summarize_round(path) for path in sorted(destination.glob("*/round-*.csv"))]
    if not rounds:
        raise ValueError(f"没有可分析的 Locust CSV: {destination}")
    write_csv(destination / "rounds.csv", rounds)
    groups = []
    for phase in PHASES:
        for scenario in SCENARIOS:
            selected = [row for row in rounds if (row["phase"], row["scenario"], row["aborted"]) == (phase, scenario, False)]
            if not selected:
                continue
            group = {"phase": phase, "scenario": scenario, "rounds": len(selected),
                     "requests_total": sum(row["requests"] for row in selected),
                     "errors_total": sum(row["errors"] for row in selected)}
            for field in ("p50_ms", "p95_ms", "p99_ms", "rps", "error_pct"):
                values = [row[field] for row in selected]
                group.update({f"{field}_median": median(values), f"{field}_min": min(values), f"{field}_max": max(values)})
            groups.append(group)
    if groups:
        write_csv(destination / "groups.csv", groups)
    if len(groups) == len(PHASES) * len(SCENARIOS) and all(row["rounds"] == REPETITIONS for row in groups):
        comparison = []
        for scenario in SCENARIOS:
            before, after = [row for row in groups if row["scenario"] == scenario]
            row = {"scenario": scenario}
            for field in ("p50_ms", "p95_ms", "p99_ms", "rps", "error_pct"):
                key = f"{field}_median"
                row.update({f"before_{field}": before[key], f"after_{field}": after[key],
                            f"delta_{field}": after[key] - before[key]})
            comparison.append(row)
        write_csv(destination / "comparison.csv", comparison)
    print(f"已从 {len(rounds)} 轮请求 CSV 重新汇总")


def main():
    parser = argparse.ArgumentParser(description="运行本地 FastAPI 分页性能实验")
    parser.add_argument("action", choices=("init-db", "seed", "run", "analyze", "audit", "cleanup"))
    parser.add_argument("run_id", nargs="?")
    args = parser.parse_args()
    actions = {"init-db": init_database, "seed": seed, "run": run_experiment, "cleanup": cleanup}
    if args.action in actions:
        if args.run_id:
            parser.error("当前子命令无需指定运行编号")
        actions[args.action]()
        return
    if not args.run_id or not RUN_ID.fullmatch(args.run_id):
        parser.error("需要有效的运行编号 YYYYMMDDTHHMMSSfff-local-perf")
    destination = RESULTS / args.run_id
    if not destination.is_dir():
        parser.error("运行目录不存在")
    if args.action == "analyze":
        analyze(destination)
    else:
        audit = audit_qa()
        save_json(destination / "qa-audit.json", audit)
        print(audit)
        if audit.get("fixture_users") != 0 or audit.get("fixture_items") != 0:
            sys.exit(1)


if __name__ == "__main__":
    main()
