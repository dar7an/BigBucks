"""SQLite connection, schema init, transactions, and CLI."""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path

import click
from flask import current_app, g


def get_db() -> sqlite3.Connection:
    if "db" not in g:
        path = Path(current_app.config["DATABASE"])
        path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(path, detect_types=0, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.isolation_level = None  # autocommit; ledger uses explicit BEGIN IMMEDIATE
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


def close_db(_exc=None) -> None:
    db = g.pop("db", None)
    if db is not None:
        db.close()


@contextmanager
def immediate_transaction(db: sqlite3.Connection):
    """Serialize one write transaction and always release it exactly once."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
    except Exception:
        db.execute("ROLLBACK")
        raise
    else:
        db.execute("COMMIT")


def migrate_db() -> None:
    """Apply additive schema upgrades to databases created before the modernization."""
    db = get_db()
    db.execute(
        """CREATE TABLE IF NOT EXISTS login_attempts (
            attempt_key TEXT PRIMARY KEY,
            failures INTEGER NOT NULL CHECK (failures >= 0),
            first_failure REAL NOT NULL,
            locked_until REAL NOT NULL DEFAULT 0
        )"""
    )
    existing = {
        row["name"]
        for row in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()
    }
    if "holdings" in existing:
        db.execute("CREATE INDEX IF NOT EXISTS idx_holdings_ticker ON holdings(ticker)")
    if "transactions" in existing:
        db.execute(
            "CREATE INDEX IF NOT EXISTS idx_tx_user_ticker_id ON transactions(user_id, ticker, id)"
        )
        db.execute("CREATE INDEX IF NOT EXISTS idx_tx_created_at ON transactions(created_at)")
    db.commit()


def init_db() -> None:
    db = get_db()
    schema = Path(current_app.root_path) / "schema.sql"
    db.executescript(schema.read_text(encoding="utf-8"))
    db.execute("PRAGMA journal_mode = WAL")
    db.commit()
    from . import fixtures

    fixtures.seed_market(db)
    if current_app.config.get("SEED_DEMO_USERS"):
        fixtures.seed_demo_users(db, float(current_app.config["STARTING_CASH"]))


def _has_users(db: sqlite3.Connection) -> bool:
    row = db.execute(
        "SELECT name FROM sqlite_master WHERE type = 'table' AND name = 'users'"
    ).fetchone()
    if row is None:
        return False
    return bool(db.execute("SELECT EXISTS(SELECT 1 FROM users)").fetchone()[0])


@click.command("init-db")
@click.option("--yes", is_flag=True, help="Confirm wiping an existing database.")
def init_db_command(yes: bool) -> None:
    """Wipe the SQLite file, recreate tables, and seed fixture prices."""
    db = get_db()
    if _has_users(db) and not yes:
        click.confirm(
            "init-db permanently erases every account, holding, and trade. Continue?",
            abort=True,
        )
    init_db()
    click.echo("Initialized the database and seeded fixture market data.")
    if current_app.config.get("SEED_DEMO_USERS"):
        click.echo(
            "WARNING: demo accounts alice/alicepass and admin/adminpass were seeded; change them before sharing."
        )


@click.command("make-admin")
@click.argument("username")
def make_admin_command(username: str) -> None:
    """Grant the admin role to an existing username."""
    db = get_db()
    cur = db.execute("UPDATE users SET role = 'admin' WHERE username = ?", (username,))
    db.commit()
    if cur.rowcount == 0:
        raise click.ClickException(f"No user named {username!r}.")
    click.echo(f"{username} is now an admin.")


def init_app(app) -> None:
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    app.cli.add_command(make_admin_command)
    with app.app_context():
        migrate_db()
