from contextlib import contextmanager
from datetime import datetime
from uuid import UUID

import psycopg
import requests
from argon2 import PasswordHasher


PG = "host=127.0.0.1 port=55432 user=postgres password=qa-local-database"
DATABASE = "app_perf"
MARKER = "fastapi-qa performance dataset v1"
BASE_URL = "http://127.0.0.1:8032"
ITEMS = "/api/v1/items/"
PASSWORD = "qa-perf-local-only-2026"
PRIMARY = (UUID("10000000-0000-4000-8000-000000000001"), "perf-primary@example.com", 50_000)
DISTRACTOR = (UUID("10000000-0000-4000-8000-000000000002"), "perf-distractor@example.com", 10_000)
ACCOUNTS = (PRIMARY, DISTRACTOR)
LIMIT = 50
SCENARIOS = {"shallow": 0, "deep": 40_000}
TIMEOUT = (2, 5)
MAX_USERS = 8
ERROR_LIMIT = 0.02
ERROR_MIN_REQUESTS = 20
INDEX = "ix_item_owner_created_at_desc"
INDEX_COLUMNS = "(owner_id, created_at DESC)"

LIST_SQL = """SELECT item.title, item.description, item.id, item.created_at, item.owner_id
FROM public.item WHERE item.owner_id = %s ORDER BY item.created_at DESC
LIMIT %s OFFSET %s"""
COUNT_SQL = "SELECT count(*) FROM public.item WHERE item.owner_id = %s"
DATASET_SQL = """
INSERT INTO public.item (id, title, description, owner_id, created_at)
SELECT ('20000000-0000-4000-8000-' || lpad(seq::text, 12, '0'))::uuid,
       'perf-item-' || seq, repeat('x', 80),
       CASE WHEN seq %% 6 = 0 THEN %s ELSE %s END,
       TIMESTAMPTZ '2025-01-01 00:00:00+00' + seq * INTERVAL '1 second'
FROM generate_series(1, %s) AS data(seq) ORDER BY seq
"""


def init_database():
    with psycopg.connect(PG, dbname="postgres", autocommit=True) as conn:
        found = conn.execute(
            "SELECT shobj_description(oid, 'pg_database') FROM pg_database WHERE datname = %s",
            (DATABASE,),
        ).fetchone()
        if found is None:
            conn.execute("CREATE DATABASE app_perf")
            conn.execute("COMMENT ON DATABASE app_perf IS 'fastapi-qa performance dataset v1'")
        elif found != (MARKER,):
            raise RuntimeError(f"{DATABASE} 已存在，数据库标记不匹配")
    print(f"性能库 {DATABASE} 已就绪")


@contextmanager
def connect_perf(*, autocommit=False):
    with psycopg.connect(PG, dbname=DATABASE, autocommit=autocommit) as conn:
        found = conn.execute(
            """SELECT current_database(), shobj_description(oid, 'pg_database')
               FROM pg_database WHERE datname = current_database()"""
        ).fetchone()
        if found != (DATABASE, MARKER):
            raise RuntimeError("性能库连接或标记不匹配")
        yield conn


def fixture_counts(conn):
    return dict(conn.execute("SELECT owner_id, count(*) FROM public.item GROUP BY owner_id"))


def verify_dataset(conn):
    users = set(conn.execute('SELECT id, email, is_active, is_superuser FROM public."user"'))
    expected_users = {(owner, email, True, False) for owner, email, _ in ACCOUNTS}
    counts = fixture_counts(conn)
    if users != expected_users or counts != {owner: count for owner, _, count in ACCOUNTS}:
        raise RuntimeError("性能库的账号或数据量与实验夹具不符")
    return {email: counts[owner] for owner, email, _ in ACCOUNTS}


def seed():
    with connect_perf() as conn:
        if not conn.execute('SELECT EXISTS (SELECT FROM public."user")').fetchone()[0]:
            with conn.cursor() as cursor:
                cursor.executemany(
                    '''INSERT INTO public."user"
                       (id, email, is_active, is_superuser, hashed_password, created_at)
                       VALUES (%s, %s, true, false, %s, TIMESTAMPTZ '2025-01-01 00:00:00+00')''',
                    [(owner, email, PasswordHasher().hash(PASSWORD)) for owner, email, _ in ACCOUNTS],
                )
                cursor.execute(DATASET_SQL, (DISTRACTOR[0], PRIMARY[0], PRIMARY[2] + DISTRACTOR[2]))
        counts = verify_dataset(conn)
    with connect_perf(autocommit=True) as conn:
        conn.execute('VACUUM (ANALYZE) public.item, public."user"')
    print(counts)


def cleanup():
    with connect_perf() as conn:
        for owner, email, _ in ACCOUNTS:
            conn.execute('DELETE FROM public."user" WHERE id = %s AND email = %s', (owner, email))
        residue = fixture_residue(conn)
        if any(residue.values()):
            raise RuntimeError(f"清理后发现不匹配的夹具账号或条目，已回滚删除: {residue}")
    print(f"性能夹具清理完成: {residue}")


def fixture_residue(conn):
    ids = [account[0] for account in ACCOUNTS]
    emails = [account[1] for account in ACCOUNTS]
    return {
        "fixture_users": conn.execute(
            'SELECT count(*) FROM public."user" WHERE id = ANY(%s) OR email = ANY(%s)',
            (ids, emails),
        ).fetchone()[0],
        "fixture_items": conn.execute(
            "SELECT count(*) FROM public.item WHERE owner_id = ANY(%s)", (ids,)
        ).fetchone()[0],
    }


def audit_qa():
    with psycopg.connect(PG, dbname="fastapi_qa", options="-c default_transaction_read_only=on") as conn:
        if conn.execute("SELECT current_database(), current_setting('transaction_read_only')").fetchone() != (
            "fastapi_qa", "on",
        ):
            raise RuntimeError("回归库审计需要只读连接")
        tables = {"users": 'public."user"', "items": "public.item"}
        if any(conn.execute("SELECT to_regclass(%s)", (table,)).fetchone()[0] is None for table in tables.values()):
            return {"database": "fastapi_qa", "read_only": True, "schema_present": False}
        sizes = {
            label: conn.execute(f"SELECT count(*) FROM {table}").fetchone()[0]
            for label, table in tables.items()
        }
        return {"database": "fastapi_qa", "read_only": True, "schema_present": True, **sizes, **fixture_residue(conn)}


def preflight():
    with connect_perf() as conn, requests.Session() as http:
        http.trust_env = False
        counts = verify_dataset(conn)
        primary_headers = None
        checks = {"database": DATABASE, "scenario_checks": [], "fixture_rows": counts}
        seen = {}
        for owner, email, _ in ACCOUNTS:
            login = http.post(
                BASE_URL + "/api/v1/login/access-token",
                data={"username": email, "password": PASSWORD}, timeout=TIMEOUT,
            )
            login.raise_for_status()
            headers = {"Authorization": "Bearer " + login.json()["access_token"]}
            scenarios = SCENARIOS if owner == PRIMARY[0] else {"shallow": 0}
            if owner == PRIMARY[0]:
                primary_headers = headers
            for scenario, offset in scenarios.items():
                reply = http.get(
                    BASE_URL + ITEMS, params={"skip": offset, "limit": LIMIT},
                    headers=headers, timeout=TIMEOUT,
                )
                reply.raise_for_status()
                body = reply.json()
                rows = conn.execute(LIST_SQL, (owner, LIMIT, offset)).fetchall()
                dates = [row[3] for row in rows]
                expected_count = conn.execute(COUNT_SQL, (owner,)).fetchone()[0]
                actual = body["data"]
                ids = [item["id"] for item in actual]
                assertions = {
                    "full_page": len(actual) == LIMIT,
                    "owner_matches": all(item["owner_id"] == str(owner) for item in actual),
                    "matches_ordered_database_page": ids == [str(row[2]) for row in rows],
                    "count_matches": body["count"] == expected_count,
                    "created_at_strictly_descending": (
                        [datetime.fromisoformat(item["created_at"]) for item in actual] == dates
                        and all(left > right for left, right in zip(dates, dates[1:]))
                    ),
                }
                if not all(assertions.values()):
                    failed = [name for name, passed in assertions.items() if not passed]
                    raise RuntimeError(f"分页校验失败: {email} {scenario} {failed}")
                checks["scenario_checks"].append({
                    "scenario": scenario, "email": email, "owner_id": str(owner),
                    "skip": offset, "limit": LIMIT, "rows": len(actual),
                    "api_count": body["count"], "db_count": expected_count, **assertions,
                    "first_created_at": actual[0]["created_at"],
                    "last_created_at": actual[-1]["created_at"],
                })
                seen[email] = ids[0]
        denied = http.get(BASE_URL + ITEMS + seen[DISTRACTOR[1]], headers=primary_headers, timeout=TIMEOUT)
        if denied.status_code != 403:
            raise RuntimeError(f"主账号访问干扰账号条目时预期 403，实测 {denied.status_code}")
        checks["cross_owner_item_status"] = denied.status_code
        return primary_headers, checks
