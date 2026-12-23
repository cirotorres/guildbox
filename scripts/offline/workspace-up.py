"""Foreground supervisor for a dedicated synthetic GuildBox workspace."""
import fcntl
import os
import signal
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/offline/workspace.sh"
LAB = Path(os.environ["GB_LAB"]).resolve()
RUNTIME = Path(os.getenv("GB_RUNTIME", ROOT / "runtime"))
PG = Path(os.getenv("GB_PGBIN", RUNTIME / "postgresql/usr/lib/postgresql/16/bin"))
PORTS = {key: int(os.environ[f"GB_{key.upper()}_PORT"]) for key in ("api", "web", "ollama")}
children = []
opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def call(*args):
    return ["bash", str(SCRIPT), *args]


def start(name):
    with (LAB / "logs" / f"{name}.log").open("ab") as log:
        proc = subprocess.Popen(
            call("serve", name), cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
    children.append((name, proc))


def check_children():
    for name, proc in children:
        if proc.poll() is not None:
            raise RuntimeError(f"{name} exited: see {LAB}/logs/{name}.log")


def wait_for(name, probe):
    deadline = time.monotonic() + 90
    while time.monotonic() < deadline:
        check_children()
        try:
            if probe():
                print(f"{name}: ready", flush=True)
                return
        except OSError:
            pass
        time.sleep(0.5)
    raise RuntimeError(f"{name} readiness timed out")


def http(port, path):
    with opener.open(f"http://127.0.0.1:{port}{path}", timeout=2) as response:
        return response.status == 200


def ready_pg():
    return subprocess.run(
        [str(PG / "pg_isready"), "-h", str(LAB / "pgsock"), "-p", "5432", "-U", "guildbox"],
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    ).returncode == 0


def ready_redis():
    return subprocess.run(
        ["redis-cli", "-s", str(LAB / "redis/redis.sock"), "ping"],
        capture_output=True,
    ).stdout.strip() == b"PONG"


def stop():
    # Only signal process groups created and still owned by this supervisor.
    for name, proc in reversed(children):
        if proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            print(f"{name} still stopping; inspect its terminal/log, no forced kill.", flush=True)


def main():
    if not (LAB / "offline.env").is_file() or not (LAB / "pgdata/PG_VERSION").is_file():
        raise SystemExit("Run workspace.sh setup first.")
    # No double startup, no reused sockets/ports.
    with (LAB / "workspace.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("This LAB already has a foreground supervisor.")
        for port in PORTS.values():
            with socket.socket() as sock:
                # Permit a normal restart while previous connections are in TIME_WAIT.
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                try:
                    sock.bind(("127.0.0.1", port))
                except OSError:
                    raise SystemExit(f"Port {port} unavailable; no services started.")
        if ready_pg() or ready_redis():
            raise SystemExit("Private socket already active; no services started.")
        config = (LAB / "offline.env").read_text()
        if f"OLLAMA_BASE_URL=http://127.0.0.1:{PORTS['ollama']}\n" not in config:
            raise SystemExit("Configured Ollama port differs; use original port or fresh LAB.")
        if f"FRONTEND_URL=http://localhost:{PORTS['web']}\n" not in config:
            raise SystemExit("Configured frontend port differs; use original port or fresh LAB.")
        def terminate(_signum, _frame):
            raise KeyboardInterrupt
        signal.signal(signal.SIGTERM, terminate)
        try:
            start("pg")
            wait_for("PostgreSQL", ready_pg)
            subprocess.run(call("migrate"), cwd=ROOT, check=True)
            start("redis")
            wait_for("Redis", ready_redis)
            start("ollama")
            wait_for("Ollama", lambda: http(PORTS["ollama"], "/api/tags"))
            start("api")
            wait_for("API", lambda: http(PORTS["api"], "/health"))
            start("worker")
            start("web")
            wait_for("Frontend", lambda: http(PORTS["web"], "/"))
            print(f"GuildBox ready: http://127.0.0.1:{PORTS['web']}", flush=True)
            print(f"Swagger: http://127.0.0.1:{PORTS['api']}/docs", flush=True)
            print("Keep this terminal open. Ctrl-C stops only this LAB.", flush=True)
            while True:
                check_children()
                time.sleep(1)
        except KeyboardInterrupt:
            print("Stopping workspace...", flush=True)
        finally:
            stop()


if __name__ == "__main__":
    main()
