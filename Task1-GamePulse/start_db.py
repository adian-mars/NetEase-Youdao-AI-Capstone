"""Local Docker Compose launcher. Run via the project Python on Windows."""
import os
import re
import secrets
import subprocess
import sys
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FILE = ROOT / ".env.gamepulse"
COMPOSE = ["docker", "compose", "--project-name", "gamepulse", "--file", "compose.yaml"]


def password(path=FILE, create=False):
    if create and not path.exists():
        with path.open("x", encoding="ascii") as f:
            f.write("GP_DB_PASSWORD=" + secrets.token_hex(32) + "\n")
    match = re.fullmatch("GP_DB_PASSWORD=([a-f0-9]{64})", path.read_text(encoding="ascii").strip())
    if not match:
        raise ValueError("Invalid local database configuration. Existing file left unchanged.")
    return match[1]


def local_uri():
    return f"postgresql://gamepulse:{password()}@127.0.0.1:55432/gamepulse?connect_timeout=8"


def verify():
    from engine import connect
    with closing(connect("postgres")) as db:
        version = db.execute("select extversion from pg_extension where extname='vector'").fetchone()[0]
        db.execute("create temp table gp_probe (v vector(3))")
        db.execute("insert into gp_probe values ('[1,2,3]')")
        distance = db.execute("select v <-> '[1,2,4]'::vector from gp_probe").fetchone()[0]
        if distance != 1:
            raise RuntimeError("Unexpected vector distance")
        count = db.execute("select count(*) from posts").fetchone()[0]
        db.rollback()
        print(f"PASS PostgreSQL + pgvector {version} | read/write OK | distance={distance} | posts={count}")


def main():
    import psycopg
    subprocess.run(["docker","version","--format","{{.Server.Version}}"],check=True)
    env = dict(os.environ, GP_DB_PASSWORD=password(create=True))
    subprocess.run(COMPOSE + ["up", "-d", "--wait", "--wait-timeout", "120", "db"],
                   cwd=ROOT, env=env, check=True)
    os.environ["GP_POSTGRES"] = local_uri()
    verify()


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(f"Docker command failed (exit {exc.returncode}). See Docker output above.")
    except Exception as exc:
        msg = str(exc)
        if FILE.exists():
            msg = msg.replace(password(), "[redacted]") if "postgresql://" in msg else msg
        sys.exit(f"FAIL {type(exc).__name__}: {msg}")
