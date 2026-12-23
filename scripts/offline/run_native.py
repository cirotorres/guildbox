"""Run a command against an explicitly provisioned, synthetic native LAB."""
import argparse
import os
from pathlib import Path

from dotenv import dotenv_values


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--lab", required=True, type=Path)
    parser.add_argument("--source", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    lab = args.lab.resolve()
    backend = args.source.resolve() / "backend"
    python = lab / "venv/bin/python"
    command = args.command
    if command and command[0] == "--":
        command = command[1:]
    if not command:
        parser.error("provide Python arguments after --")
    if not (backend / "app/core/config.py").is_file() or (backend / ".env").exists():
        parser.error("use a clean source checkout/snapshot without backend/.env")
    if not (lab / "offline.env").is_file() or not python.is_file():
        parser.error("LAB must be provisioned with offline.env and venv")
    config = dotenv_values(lab / "offline.env", interpolate=False)
    if config.get("NETWORK_PROFILE") != "offline":
        parser.error("only synthetic offline LAB configurations are supported")
    # Do not import the source from a user's real virtualenv or inherited env.
    env = {
        "PATH": f"{lab}/venv/bin:/usr/bin:/bin",
        "HOME": str(lab / "home"),
        "LANG": "C.UTF-8",
        "PYTHONPATH": str(backend),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    env.update({k: v for k, v in config.items() if v is not None})
    os.chdir(backend)
    os.execve(str(python), [str(python), *command], env)


if __name__ == "__main__":
    main()
