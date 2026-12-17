"""SQLite connection handling (one connection per request)."""
import sqlite3
from pathlib import Path

import click
from flask import current_app, g


def get_db() -> sqlite3.Connection:
    """Return the connection for the current request, opening it if needed."""
    if "db" not in g:
        g.db = sqlite3.connect(current_app.config["DATABASE"])
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None) -> None:
    """Close the connection at the end of the request."""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def init_db() -> None:
    """Create all tables from schema.sql (does nothing for existing tables)."""
    schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
    try:
        get_db().executescript(schema)
        _migrate(get_db())
    except sqlite3.Error as exc:
        raise RuntimeError(f"Could not initialise the database: {exc}") from exc


# Columns added after the first release: (table, column, definition).
# CREATE TABLE IF NOT EXISTS leaves an old table unchanged, so they are added here.
MIGRATIONS = [
    ("decks", "deleted_at", "TEXT"),
    ("cards", "deleted_at", "TEXT"),
]


def _migrate(conn) -> None:
    """Add missing columns to databases created by an older version (keeps all data)."""
    for table, column, definition in MIGRATIONS:
        existing = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
        if column not in existing:
            conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {definition}")
    conn.commit()


@click.command("init-db")
def init_db_command() -> None:
    """Flask CLI command: flask --app app init-db"""
    init_db()
    click.echo("Database is ready.")


def init_app(app) -> None:
    app.teardown_appcontext(close_db)
    app.cli.add_command(init_db_command)
    with app.app_context():
        init_db()
