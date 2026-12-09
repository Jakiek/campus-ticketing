"""Database layer (SQLAlchemy 2.x Core). One code path, two backends:

  DB_HOST empty -> SQLite file at DB_PATH (local dev, unit tests)
  DB_HOST set   -> MySQL (Amazon RDS) via PyMySQL, TLS verified against DB_SSL_CA
"""

import logging
import os
import time

from sqlalchemy import (
    Column, Integer, MetaData, String, Table, Text, create_engine, text,
)
from sqlalchemy.engine import URL, Engine

log = logging.getLogger("ticket-service.db")

metadata = MetaData()

tickets = Table(
    "tickets",
    metadata,
    Column("ticketId", Integer, primary_key=True, autoincrement=True),
    Column("title", String(120), nullable=False),
    Column("description", Text, nullable=False),  # no DEFAULT: MySQL TEXT cannot have a literal one
    Column("category", String(20), nullable=False),
    Column("location", String(120), nullable=False),
    Column("reporterName", String(120), nullable=False),
    Column("reporterEmail", String(160), nullable=False),
    Column("priority", String(10), nullable=False, server_default="MEDIUM"),
    Column("status", String(20), nullable=False, server_default="OPEN"),
    Column("assignee", String(120), nullable=True),
    Column("createdAt", String(32), nullable=False),
    Column("updatedAt", String(32), nullable=False),
    sqlite_autoincrement=True,
    mysql_engine="InnoDB",
    mysql_charset="utf8mb4",
)

COLUMNS = [c.name for c in tickets.columns]


class ConfigError(RuntimeError):
    """Invalid or missing database configuration (raised at startup, fail fast)."""


def backend_name(env=None) -> str:
    env = os.environ if env is None else env
    return "mysql" if env.get("DB_HOST", "").strip() else "sqlite"


def build_engine(env=None) -> Engine:
    env = os.environ if env is None else env
    host = env.get("DB_HOST", "").strip()

    if not host:
        path = env.get("DB_PATH", "/data/tickets.db")
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        return create_engine(URL.create("sqlite", database=path))

    password = env.get("DB_PASSWORD", "")
    ca = env.get("DB_SSL_CA", "")
    if not password:
        raise ConfigError("DB_HOST is set but DB_PASSWORD is empty")
    if not ca:
        raise ConfigError("DB_HOST is set but DB_SSL_CA is empty (TLS is required)")
    if not os.path.isfile(ca):
        raise ConfigError(f"DB_SSL_CA file not found: {ca}")
    try:
        port = int(env.get("DB_PORT", "3306") or "3306")
    except ValueError:
        raise ConfigError("DB_PORT must be an integer") from None

    url = URL.create(
        "mysql+pymysql",
        username=env.get("DB_USER", "ticket_app"),
        password=password,  # URL.create escapes special characters
        host=host,
        port=port,
        database=env.get("DB_NAME", "campus_ticketing"),
        query={"charset": "utf8mb4"},
    )
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_recycle=280,
        connect_args={
            "ssl_ca": ca,
            "ssl_verify_cert": True,
            "ssl_verify_identity": True,
            # Bounded waits so a lost database makes /health answer 503 quickly instead of hanging
            "connect_timeout": 5,
            "read_timeout": 10,
            "write_timeout": 10,
        },
    )


def init_db(env=None, sleep=time.sleep) -> Engine:
    """Build the engine, wait for the database, create the table if missing."""
    env = os.environ if env is None else env
    engine = build_engine(env)  # config errors are raised immediately, no retry
    retries = max(1, int(env.get("DB_CONNECT_RETRIES", "10")))
    delay = float(env.get("DB_CONNECT_DELAY", "3"))
    for attempt in range(1, retries + 1):
        try:
            log.info("database connect attempt %d/%d (%s)", attempt, retries, backend_name(env))
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            # No-op when the table exists (checks first, so no CREATE privilege needed then)
            metadata.create_all(engine)
            log.info("database ready")
            return engine
        except Exception as exc:  # noqa: BLE001
            log.warning("database not ready: %s: %s", type(exc).__name__, exc)
            if attempt == retries:
                raise
            sleep(delay)
    raise AssertionError("unreachable")
