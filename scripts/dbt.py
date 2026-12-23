"""Run the repository-local dbt executable with settings from the ignored .env."""

from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
ENV_FILE = ROOT / ".env"
DBT_EXECUTABLE = ROOT / ".venv" / "bin" / "dbt"


def load_local_environment() -> None:
    if not ENV_FILE.is_file():
        raise FileNotFoundError(
            f"{ENV_FILE} is missing; start the project's PostgreSQL service first"
        )
    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if separator:
            os.environ.setdefault(key.strip(), value.strip())


def main(argv: list[str] | None = None) -> int:
    if not DBT_EXECUTABLE.is_file():
        raise FileNotFoundError(
            f"{DBT_EXECUTABLE} is missing; install dbt with "
            "python3 -m venv .venv && .venv/bin/pip install -r requirements-dbt.txt"
        )
    load_local_environment()
    arguments = sys.argv[1:] if argv is None else argv
    if not arguments:
        arguments = ["--help"]
    if arguments[0].startswith("-"):
        command = [str(DBT_EXECUTABLE), *arguments]
    else:
        command = [
            str(DBT_EXECUTABLE),
            arguments[0],
            "--project-dir",
            str(ROOT / "dbt"),
            "--profiles-dir",
            str(ROOT / "profiles"),
            *arguments[1:],
        ]
    return subprocess.run(command, cwd=ROOT, env=os.environ.copy(), check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
