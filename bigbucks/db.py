"""Database engine, per-request sessions, Alembic integration, and CLI."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import click
from flask import Flask, current_app, g
from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.engine import make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from .config import normalize_database_url

MIGRATIONS_DIR = Path(__file__).resolve().parent / "migrations"


def database_url(app: Flask) -> str:
    url = str(app.config.get("DATABASE_URL") or "")
    if url:
        return normalize_database_url(url)
    path = Path(app.instance_path) / "bigbucks.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return f"sqlite:///{path}"


def build_engine(url: str) -> Engine:
    parsed = make_url(url)
    if parsed.get_backend_name() != "sqlite":
        return create_engine(url, pool_pre_ping=True, hide_parameters=True, future=True)
    engine = create_engine(url, connect_args={"timeout": 15}, hide_parameters=True, future=True)

    @event.listens_for(engine, "connect")
    def _sqlite_connect(dbapi_conn: Any, _record: Any) -> None:
        # Let SQLAlchemy own transaction boundaries so we can BEGIN IMMEDIATE.
        dbapi_conn.isolation_level = None
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys = ON")
        cur.execute("PRAGMA busy_timeout = 15000")
        if parsed.database and parsed.database != ":memory:":
            cur.execute("PRAGMA journal_mode = WAL")
        cur.close()

    @event.listens_for(engine, "begin")
    def _sqlite_begin(conn: Any) -> None:
        # Serialize writers up front; avoids SQLITE_BUSY on lock upgrade mid-transaction.
        conn.exec_driver_sql("BEGIN IMMEDIATE")

    return engine


def get_engine() -> Engine:
    return current_app.extensions["bigbucks_engine"]


@event.listens_for(Session, "before_flush")
def _mark_uncommitted_writes(session: Session, _flush_context: Any, _instances: Any) -> None:
    if session.new or session.dirty or session.deleted:
        session.info["bigbucks_uncommitted_writes"] = True


@event.listens_for(Session, "after_commit")
def _clear_writes_after_commit(session: Session) -> None:
    session.info.pop("bigbucks_uncommitted_writes", None)


@event.listens_for(Session, "after_rollback")
def _clear_writes_after_rollback(session: Session) -> None:
    session.info.pop("bigbucks_uncommitted_writes", None)


def get_session() -> Session:
    if "db_session" not in g:
        g.db_session = current_app.extensions["bigbucks_sessionmaker"]()
    return g.db_session


def require_clean_session(session: Session, operation: str) -> None:
    """Fail instead of committing or rolling back work owned by another operation."""
    if (
        session.new
        or session.dirty
        or session.deleted
        or session.info.get("bigbucks_uncommitted_writes")
    ):
        raise RuntimeError(f"{operation} requires a session without uncommitted work")


def close_session(_exc: BaseException | None = None) -> None:
    session = g.pop("db_session", None)
    if session is not None:
        session.close()


@contextmanager
def transaction() -> Iterator[Session]:
    """Run one unit of work; commit on success, roll back on any error."""
    session = get_session()
    require_clean_session(session, "transaction()")
    try:
        yield session
        session.commit()
    except BaseException:
        session.rollback()
        raise


def is_postgres() -> bool:
    return get_engine().dialect.name == "postgresql"


def alembic_config(url: str):
    from alembic.config import Config as AlembicConfig

    cfg = AlembicConfig()
    cfg.set_main_option("script_location", str(MIGRATIONS_DIR))
    cfg.set_main_option("sqlalchemy.url", url.replace("%", "%%"))
    return cfg


def upgrade_database(app: Flask, revision: str = "head") -> None:
    from alembic import command

    cfg = alembic_config(database_url(app))
    with app.extensions["bigbucks_engine"].begin() as connection:
        cfg.attributes["connection"] = connection
        command.upgrade(cfg, revision)


def migration_status(app: Flask) -> tuple[str | None, str | None]:
    """Return (current, head) revision identifiers without noisy Alembic runtime logs."""
    from alembic.script import ScriptDirectory

    head = app.extensions.get("bigbucks_migration_head")
    if head is None:
        script = ScriptDirectory.from_config(alembic_config(database_url(app)))
        head = script.get_current_head()
        app.extensions["bigbucks_migration_head"] = head
    with app.extensions["bigbucks_engine"].connect() as connection:
        try:
            current = connection.scalar(text("SELECT version_num FROM alembic_version"))
        except SQLAlchemyError:
            connection.rollback()
            current = None
    return current, head


def ping() -> None:
    with get_engine().connect() as connection:
        connection.execute(text("SELECT 1"))


@click.group("db")
def db_cli() -> None:
    """Database migrations."""


@db_cli.command("upgrade")
@click.argument("revision", default="head")
def upgrade_command(revision: str) -> None:
    """Apply Alembic migrations (non-destructive)."""
    upgrade_database(current_app._get_current_object(), revision)  # type: ignore[attr-defined]
    click.echo(f"Database upgraded to {revision}.")


@db_cli.command("current")
def current_command() -> None:
    """Show the applied and head migration revisions."""
    current, head = migration_status(current_app._get_current_object())  # type: ignore[attr-defined]
    click.echo(f"current={current} head={head}")


def init_app(app: Flask) -> None:
    engine = app.extensions.get("bigbucks_engine") or build_engine(database_url(app))
    app.extensions["bigbucks_engine"] = engine
    app.extensions["bigbucks_sessionmaker"] = sessionmaker(
        bind=engine, expire_on_commit=False, future=True
    )
    app.teardown_appcontext(close_session)
    app.cli.add_command(db_cli)
    if app.config.get("AUTO_MIGRATE"):
        upgrade_database(app)
