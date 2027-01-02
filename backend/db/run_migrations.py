"""Transactional runner for canonical PostgreSQL/Supabase SQL migrations.

Usage:
    python -m db.run_migrations [--database-url postgresql://...] [--demo-seed]

Migrations are applied in lexicographic order and recorded in public.schema_migrations.
Each migration file manages its own BEGIN/COMMIT transaction. DATABASE_URL is loaded from
the backend .env file unless already set in the process environment.
"""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import psycopg
from dotenv import load_dotenv

DB_DIR = Path(__file__).resolve().parent
MIGRATIONS_DIR = DB_DIR / "migrations"
SEEDS_DIR = DB_DIR / "seeds"


def _ensure_ledger(conn: psycopg.Connection[object]) -> None:
    with conn.transaction():
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS public.schema_migrations (
                version text PRIMARY KEY,
                applied_at timestamptz NOT NULL DEFAULT now()
            )
            """
        )


def _applied_versions(conn: psycopg.Connection[object]) -> set[str]:
    rows = conn.execute("SELECT version FROM public.schema_migrations").fetchall()
    return {str(row[0]) for row in rows}


def apply_migrations(dsn: str, *, demo_seed: bool = False) -> list[str]:
    """Apply pending SQL migrations (and optionally the clearly labeled demo seed)."""
    applied: list[str] = []
    with psycopg.connect(dsn, autocommit=True) as conn:
        _ensure_ledger(conn)
        done = _applied_versions(conn)

        files = sorted(MIGRATIONS_DIR.glob("*.sql"))
        if demo_seed:
            files.extend(sorted(SEEDS_DIR.glob("*.sql")))

        for path in files:
            version = path.name
            if version in done:
                continue
            sql = path.read_text(encoding="utf-8")
            conn.execute(sql)
            with conn.transaction():
                conn.execute(
                    "INSERT INTO public.schema_migrations (version) VALUES (%s)", (version,)
                )
            applied.append(version)
    return applied


def main() -> None:
    load_dotenv(DB_DIR.parent / ".env")
    parser = argparse.ArgumentParser(description="Apply Group2 Academy AI PostgreSQL migrations")
    parser.add_argument(
        "--database-url",
        default=os.getenv("DATABASE_URL"),
        help="PostgreSQL/Supabase DSN (defaults to DATABASE_URL)",
    )
    parser.add_argument(
        "--demo-seed",
        action="store_true",
        help="Apply demonstration records from db/seeds (NEVER use in production)",
    )
    args = parser.parse_args()
    if not args.database_url:
        raise SystemExit("DATABASE_URL or --database-url is required")

    for version in apply_migrations(args.database_url, demo_seed=args.demo_seed):
        print(f"Applied {version}")


if __name__ == "__main__":
    main()
