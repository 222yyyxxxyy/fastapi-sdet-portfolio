import os
from pathlib import Path

import psycopg
from dotenv import dotenv_values


def connect_database(*, read_only: bool = True) -> psycopg.Connection:
    local_config = dotenv_values(Path(__file__).resolve().parents[1] / ".env")
    dsn = os.environ.get("QA_DATABASE_URL") or os.environ.get("DATABASE_URL")
    dsn = dsn or local_config.get("DATABASE_URL")
    if not dsn:
        raise ValueError("Set QA_DATABASE_URL or configure DATABASE_URL in .env")
    connection = psycopg.connect(
        dsn.replace("postgresql+psycopg://", "postgresql://", 1),
        autocommit=True,
        options="-c default_transaction_read_only=on" if read_only else None,
    )
    if not read_only and (
        connection.info.hostaddr not in {"127.0.0.1", "::1"}
        or connection.info.dbname != "fastapi_qa"
    ):
        connection.close()
        raise ValueError("Test cleanup requires the local fastapi_qa database")
    return connection
