"""Create and start this project's isolated local PostgreSQL container."""

from __future__ import annotations

import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import time


PROJECT_ROOT = Path(__file__).resolve().parents[2]
ENV_FILE = PROJECT_ROOT / ".env"
CONTAINER_NAME = "k2kali-postgres"
VOLUME_NAME = "k2kali-postgres-data"
IMAGE = "postgres:14.11"
PROJECT_LABEL = "com.siqbal13.kali2kali.project"
PROJECT_LABEL_VALUE = "vaccine-data-pipeline"
SERVICE_LABEL = "com.siqbal13.kali2kali.service"
PORT_CANDIDATES = range(5432, 5450)


def read_settings(env_file: Path = ENV_FILE) -> dict[str, str]:
    if not env_file.is_file():
        raise FileNotFoundError(
            f"{env_file} is missing; start the project database first"
        )
    settings: dict[str, str] = {}
    for line in env_file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        if separator:
            settings[key.strip()] = value.strip()
    required = {
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "K2KALI_DB_PORT",
    }
    missing = required - settings.keys()
    if missing:
        raise ValueError(f"{env_file} is missing settings: {', '.join(sorted(missing))}")
    return settings


def _docker(*args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["docker", *args],
        check=check,
        capture_output=True,
        text=True,
    )


def _inspect_container() -> dict | None:
    result = _docker("inspect", "--type", "container", CONTAINER_NAME, check=False)
    if result.returncode:
        return None
    return json.loads(result.stdout)[0]


def _inspect_volume() -> dict | None:
    result = _docker("volume", "inspect", VOLUME_NAME, check=False)
    if result.returncode:
        return None
    return json.loads(result.stdout)[0]


def _assert_project_owned(labels: dict[str, str] | None, resource: str) -> None:
    if not labels or labels.get(PROJECT_LABEL) != PROJECT_LABEL_VALUE:
        raise RuntimeError(
            f"{resource} named for this project already exists but is not "
            "labeled as project-owned; it was left unchanged"
        )


def _port_is_available(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        try:
            listener.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def _choose_port() -> int:
    for port in PORT_CANDIDATES:
        if _port_is_available(port):
            return port
    raise RuntimeError("no available localhost port in the range 5432-5449")


def _write_settings(port: int) -> dict[str, str]:
    password = secrets.token_hex(32)
    settings = {
        "POSTGRES_DB": "k2kali",
        "POSTGRES_USER": "k2kali",
        "POSTGRES_PASSWORD": password,
        "K2KALI_DB_PORT": str(port),
    }
    contents = "".join(f"{key}={value}\n" for key, value in settings.items())
    descriptor = os.open(ENV_FILE, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(descriptor, "w", encoding="utf-8") as env_file:
        env_file.write(contents)
    return settings


def _wait_until_ready(settings: dict[str, str]) -> None:
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        result = _docker(
            "exec",
            CONTAINER_NAME,
            "pg_isready",
            "-U",
            settings["POSTGRES_USER"],
            "-d",
            settings["POSTGRES_DB"],
            check=False,
        )
        if result.returncode == 0:
            return
        time.sleep(1)
    raise RuntimeError(f"{CONTAINER_NAME} did not become ready within 60 seconds")


def start_postgres() -> tuple[int, str]:
    """Start only the named project container, creating its own volume if needed."""
    container = _inspect_container()
    if container:
        _assert_project_owned(container.get("Config", {}).get("Labels"), CONTAINER_NAME)
        settings = read_settings()
        if container.get("State", {}).get("Running"):
            return int(settings["K2KALI_DB_PORT"]), "already running"
        _docker("start", CONTAINER_NAME)
        _wait_until_ready(settings)
        return int(settings["K2KALI_DB_PORT"]), "started existing project container"

    volume = _inspect_volume()
    if volume:
        _assert_project_owned(volume.get("Labels"), VOLUME_NAME)
    else:
        _docker(
            "volume",
            "create",
            "--label",
            f"{PROJECT_LABEL}={PROJECT_LABEL_VALUE}",
            VOLUME_NAME,
        )

    if ENV_FILE.exists():
        settings = read_settings()
        port = int(settings["K2KALI_DB_PORT"])
        if not _port_is_available(port):
            raise RuntimeError(
                f"configured port {port} is occupied; the project container was not changed"
            )
    else:
        settings = _write_settings(_choose_port())
        port = int(settings["K2KALI_DB_PORT"])

    _docker(
        "run",
        "--detach",
        "--name",
        CONTAINER_NAME,
        "--label",
        f"{PROJECT_LABEL}={PROJECT_LABEL_VALUE}",
        "--label",
        f"{SERVICE_LABEL}=postgres",
        "--publish",
        f"127.0.0.1:{port}:5432",
        "--mount",
        f"type=volume,source={VOLUME_NAME},target=/var/lib/postgresql/data",
        "--env-file",
        str(ENV_FILE),
        IMAGE,
    )
    _wait_until_ready(settings)
    return port, "created and started project container"
