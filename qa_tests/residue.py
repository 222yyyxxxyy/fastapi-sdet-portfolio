import argparse
import json
import os
from pathlib import Path
from uuid import UUID

from qa_tests.database import connect_database


def email_prefix(run_token: str) -> str:
    return f"qa-{UUID(run_token).hex}-"


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Count remaining accounts and items for a QA run"
    )
    parser.add_argument("output", type=Path)
    output = parser.parse_args().output
    prefix = email_prefix(os.environ["QA_RUN_TOKEN"])
    with connect_database() as database:
        users, items = database.execute(
            """
            WITH run_users AS (
                SELECT id FROM "user" WHERE starts_with(email, %s)
            )
            SELECT (SELECT count(*) FROM run_users),
                   (SELECT count(*) FROM item JOIN run_users ON item.owner_id = run_users.id)
            """,
            (prefix,),
        ).fetchone()

    result = {
        "email_prefix": prefix,
        "remaining_users": users,
        "remaining_items": items,
    }
    report = json.dumps(result, indent=2)
    output.write_text(report + "\n", encoding="utf-8")
    print(report)
    return int(bool(users or items))


if __name__ == "__main__":
    raise SystemExit(main())
