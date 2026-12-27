"""Start a temporary local PostgreSQL 18 cluster, apply migrations, and run DB tests.

Usage (Windows, with PostgreSQL 18 installed):
    python scripts/validate_database.py

Does not require a hosted Supabase project: creates anon/authenticated/service_role
roles locally so RLS policies can be exercised with real PostgreSQL.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = Path(os.environ.get("G2_PGDATA", r"C:\Users\dell\AppData\Local\Temp\opencode\g2-pgdata"))
PORT = 55432
DSN = f"postgresql://postgres@127.0.0.1:{PORT}/group2_academy"
ADMIN_DSN = f"postgresql://postgres@127.0.0.1:{PORT}/postgres"


def find_pg_bin() -> Path:
    candidates = [
        Path(r"C:\Program Files\PostgreSQL\18\bin"),
        Path(r"C:\Program Files\PostgreSQL\17\bin"),
    ]
    for path in candidates:
        if (path / "initdb.exe").exists():
            return path
    psql = shutil.which("initdb")
    if psql:
        return Path(psql).parent
    raise SystemExit(
        "PostgreSQL binaries (initdb) not found; install PostgreSQL 16+ or use Supabase"
    )


def psql(pg_bin: Path, dsn: str, *statements: str) -> None:
    for statement in statements:
        subprocess.run(
            [str(pg_bin / "psql"), dsn, "-v", "ON_ERROR_STOP=1"],
            input=statement,
            check=True,
            capture_output=True,
            text=True,
        )


def wait_ready(pg_bin: Path) -> bool:
    for _ in range(40):
        result = subprocess.run(
            [str(pg_bin / "pg_isready"), "-h", "127.0.0.1", "-p", str(PORT)],
            capture_output=True,
        )
        if result.returncode == 0:
            return True
        time.sleep(0.25)
    return False


def main() -> int:
    pg_bin = find_pg_bin()
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    if not (DATA_DIR / "PG_VERSION").exists():
        subprocess.run(
            [
                str(pg_bin / "initdb"),
                "-D",
                str(DATA_DIR),
                "-U",
                "postgres",
                "--auth=trust",
                "--encoding=UTF8",
                "--locale=C",
            ],
            check=True,
            capture_output=True,
            text=True,
        )

    started_here = not wait_ready(pg_bin)
    proc: subprocess.Popen[bytes] | None = None
    if started_here:
        proc = subprocess.Popen(
            [str(pg_bin / "postgres"), "-D", str(DATA_DIR), "-p", str(PORT), "-h", "127.0.0.1"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        if not wait_ready(pg_bin):
            raise SystemExit("PostgreSQL failed to start")

    try:
        psql(
            pg_bin,
            ADMIN_DSN,
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'anon') "
            "THEN CREATE ROLE anon NOLOGIN; END IF; END $$;",
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'authenticated') "
            "THEN CREATE ROLE authenticated NOLOGIN; END IF; END $$;",
            "DO $$ BEGIN IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'service_role') "
            "THEN CREATE ROLE service_role NOLOGIN BYPASSRLS; END IF; END $$;",
            "SELECT 'CREATE DATABASE group2_academy' WHERE NOT EXISTS "
            "(SELECT 1 FROM pg_database WHERE datname = 'group2_academy')\n\\gexec",
            "GRANT anon, authenticated, service_role TO postgres",
            # Validation always starts from a clean database so fixed demo UUIDs never collide.
            "SELECT pg_terminate_backend(pid) FROM pg_stat_activity "
            "WHERE datname = 'group2_academy' AND pid <> pg_backend_pid()",
            "DROP DATABASE IF EXISTS group2_academy",
            "CREATE DATABASE group2_academy",
        )

        env = {**os.environ, "TEST_DATABASE_URL": DSN, "DATABASE_URL": DSN}
        subprocess.run(
            [sys.executable, "-m", "db.run_migrations", "--database-url", DSN, "--demo-seed"],
            cwd=BACKEND_DIR,
            env=env,
            check=True,
        )
        result = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=BACKEND_DIR, env=env)
        return result.returncode
    finally:
        if started_here and proc is not None:
            if os.name == "nt":
                # PostgreSQL on Windows spawns child backends that outlive the postmaster.
                subprocess.run(["taskkill", "/IM", "postgres.exe", "/F"], capture_output=True)
            else:
                proc.terminate()
                proc.wait(timeout=10)


if __name__ == "__main__":
    raise SystemExit(main())
