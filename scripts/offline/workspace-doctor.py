"""Read-only preflight for the portable GuildBox workspace. No install or service startup."""
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
LAB = Path(os.environ["GB_LAB"]).expanduser()
RUNTIME = Path(os.environ["GB_RUNTIME"])
PG = Path(os.environ["GB_PGBIN"])
OLLAMA = Path(os.environ["GB_OLLAMA_BIN"])
MODELS = Path(os.environ["GB_OLLAMA_MODELS"])
WHEELS = Path(os.environ["GB_WHEELHOUSE"])
WHEEL_SHA = Path(os.environ["GB_WHEELHOUSE_SHA256"])
CACHE = Path(os.environ["GB_NPM_CACHE"])
GIB = 1024 ** 3
failures = []
warnings = []


def report(level, message):
    print("[{}] {}".format(level, message), flush=True)
    if level == "FALTA":
        failures.append(message)
    elif level == "ATENÇÃO":
        warnings.append(message)


def check(condition, success, failure):
    report("OK" if condition else "FALTA", success if condition else failure)
    return condition


def run(*args, cwd=None):
    try:
        return subprocess.run(
            [str(a) for a in args], cwd=cwd, capture_output=True, text=True, timeout=90
        )
    except (OSError, subprocess.TimeoutExpired):
        return None


def output(result):
    return result.stdout.strip() if result and result.returncode == 0 else ""


def section(title):
    print("\n--- {} ---".format(title), flush=True)


def nearest_existing(path):
    while not path.exists() and path != path.parent:
        path = path.parent
    return path


def verify_hashes(directory, manifest, label):
    if not directory.is_dir() or not manifest.is_file():
        report("FALTA", "{}: diretório ou manifesto SHA-256 ausente.".format(label))
        return False
    result = run("sha256sum", "--quiet", "-c", manifest.resolve(), cwd=directory)
    if result and result.returncode == 0:
        report("OK", "{}: hashes SHA-256 conferidos.".format(label))
        return True
    report("FALTA", "{}: verificação SHA-256 falhou.".format(label))
    if result:
        for line in (result.stdout + result.stderr).splitlines()[:6]:
            print("    " + line)
    return False


def check_model(name, tag):
    manifest = MODELS / "manifests/registry.ollama.ai/library" / name / tag
    try:
        data = json.loads(manifest.read_text())
        for item in [data["config"]] + data["layers"]:
            digest = item["digest"]
            if not re.fullmatch(r"sha256:[a-f0-9]{64}", digest):
                raise ValueError("digest inválido")
            blob = MODELS / "blobs" / digest.replace(":", "-")
            if not blob.is_file() or blob.stat().st_size != item["size"]:
                raise ValueError("blob ausente ou tamanho diferente: " + blob.name)
        report("OK", "{}:{}: manifesto e blobs presentes, tamanhos corretos.".format(name, tag))
    except (OSError, ValueError, KeyError, TypeError) as exc:
        report("FALTA", "{}:{}: {}".format(name, tag, exc))


def check_binary(path, label):
    if not check(path.is_file() and os.access(path, os.X_OK),
                 "{}: executável presente ({})".format(label, path),
                 "{}: executável ausente ou sem permissão ({})".format(label, path)):
        return False
    result = run("ldd", path)
    if not result or result.returncode or "not found" in result.stdout + result.stderr:
        report("FALTA", "{}: ldd não confirmou bibliotecas compatíveis.".format(label))
        if result:
            for line in (result.stdout + result.stderr).splitlines():
                if "not found" in line:
                    print("    " + line.strip())
        return False
    report("OK", "{}: bibliotecas dinâmicas resolvidas.".format(label))
    return True


def main():
    print("GuildBox | Diagnóstico de prontidão do workspace")
    section("Linux e recursos")
    check(platform.system() == "Linux", "Linux", "Linux é obrigatório.")
    check(platform.machine() in ("x86_64", "amd64"),
          "Arquitetura x86_64 compatível com o pacote.",
          "Arquitetura incompatível com os binários x86_64 do pacote.")
    print("    libc: " + (output(run("getconf", "GNU_LIBC_VERSION")) or "não identificada"))
    cpu = len(os.sched_getaffinity(0)) if hasattr(os, "sched_getaffinity") else (os.cpu_count() or 1)
    report("OK" if cpu >= 4 else "ATENÇÃO", "{} CPUs disponíveis (referência: 4).".format(cpu))
    try:
        mem = dict((k, int(v.strip().split()[0])) for k, v in
                   (line.split(":", 1) for line in Path("/proc/meminfo").read_text().splitlines()))
        total = mem["MemTotal"] / 1024 ** 2
        available = mem["MemAvailable"] / 1024 ** 2
        report("OK" if total >= 14 and available >= 6 else "ATENÇÃO",
               "RAM: {:.1f} GiB total, {:.1f} GiB disponível (referência: 16 GB, 6 GiB livres).".format(total, available))
        if mem.get("SwapTotal", 0) and mem.get("SwapFree", 0) < 256 * 1024:
            report("ATENÇÃO", "Swap quase cheia; evite inferências concorrentes.")
    except (OSError, ValueError, KeyError, IndexError):
        report("ATENÇÃO", "RAM não pôde ser medida.")
    root_mount = nearest_existing(ROOT)
    lab_mount = nearest_existing(LAB)
    same_disk = root_mount.stat().st_dev == lab_mount.stat().st_dev
    for label, mount, minimum, recommended in (
        ("Código/frontend", root_mount, 2 if same_disk else 1, 5 if same_disk else 3),
        ("LAB/venv/bancos", lab_mount, 2 if same_disk else 1, 5 if same_disk else 3),
    ):
        usage = shutil.disk_usage(mount)
        free = usage.free / GIB
        # Match df's usable-space percentage (exclude reserved filesystem blocks).
        percent = 100 * usage.used / max(1, usage.used + usage.free)
        level = "FALTA" if free < minimum else ("ATENÇÃO" if free < recommended or percent >= 95 else "OK")
        report(level, "{}: {:.1f} GiB livres, {:.0f}% utilizado em {} (reserva estimada: {} GiB).".format(
            label, free, percent, mount, recommended))
    if same_disk:
        print("    Código e LAB compartilham o mesmo espaço; não somar os valores.")

    section("Ferramentas necessárias")
    for tool in ("git", "bash", "python3.12", "node", "npm", "redis-server", "redis-cli", "curl", "sha256sum", "ldd"):
        path = shutil.which(tool)
        # Git is for review/checkpoints, not required for the running stack.
        if tool == "git" and not path:
            report("ATENÇÃO", "Git ausente: revisão de código por checkpoint indisponível.")
        else:
            check(path, "{}: {}".format(tool, path), "{} não encontrado no PATH.".format(tool))
    python = output(run("python3.12", "--version"))
    check(python.startswith("Python 3.12."), python, "Python 3.12 não executa.")
    check(output(run("python3.12", "-B", "-c", "import venv, ensurepip; print('OK')")) == "OK",
          "Python venv/ensurepip disponíveis.", "Python sem venv/ensurepip.")
    node = output(run("node", "--version"))
    match = re.fullmatch(r"v(\d+)\.(\d+)\.(\d+)", node)
    version = tuple(map(int, match.groups())) if match else (0, 0, 0)
    check((version[0] == 20 and version >= (20, 19, 0)) or version >= (22, 12, 0),
          "Node {} compatível com Vite 7.".format(node), "Node incompatível com Vite 7 (20.19+ ou 22.12+).")
    print("    npm: " + (output(run("npm", "--version")) or "não identificado"))
    print("    Opcionais: make={}, tmux={}, Docker/GPU/apt não necessários.".format(
        shutil.which("make") or "ausente", shutil.which("tmux") or "ausente"))

    section("PostgreSQL e Ollama portáteis")
    pg_ok = check_binary(PG / "postgres", "PostgreSQL")
    for binary in ("initdb", "pg_config", "pg_isready", "psql", "createdb"):
        path = PG / binary
        check(path.is_file() and os.access(path, os.X_OK),
              "{} disponível.".format(binary), "{} ausente ou sem permissão.".format(path))
    if pg_ok:
        version = output(run(PG / "postgres", "--version"))
        check(bool(version), version, "PostgreSQL não executa --version.")
    share = output(run(PG / "pg_config", "--sharedir"))
    lib = output(run(PG / "pg_config", "--pkglibdir"))
    for ext in ("vector", "pg_trgm", "btree_gist"):
        control = Path(share) / "extension" / (ext + ".control") if share else None
        binary = Path(lib) / (ext + ".so") if lib else None
        if control and control.is_file() and binary and binary.is_file():
            match = re.search(r"default_version\s*=\s*'([^']+)'", control.read_text())
            version = match.group(1) if match else "desconhecida"
            result = run("ldd", binary)
            check(result and result.returncode == 0 and "not found" not in result.stdout + result.stderr,
                  "{} {}: extensão e biblioteca presentes.".format(ext, version),
                  "{}: dependência dinâmica não resolvida.".format(ext))
            if ext == "vector" and version != "0.8.4":
                report("ATENÇÃO", "pgvector {} difere da baseline 0.8.4.".format(version))
        else:
            report("FALTA", "{}: extensão/biblioteca não encontrada no PostgreSQL selecionado.".format(ext))
    check_binary(OLLAMA, "Ollama CPU")

    section("Artefatos e integridade")
    verify_hashes(RUNTIME, RUNTIME / "SHA256SUMS", "Runtime completo")
    verify_hashes(WHEELS, WHEEL_SHA, "Wheelhouse Python")
    check(CACHE.is_dir() and (CACHE / "_cacache").is_dir()
          and any((CACHE / "_cacache").iterdir()),
          "Cache npm presente.", "Cache npm ausente ou vazio.")
    for name, tag in (("llama3.2", "3b"), ("embeddinggemma", "latest")):
        check_model(name, tag)
    # Overrides are not covered by the package manifest. Presence alone is insufficient.
    if any(path.resolve() != expected.resolve() for path, expected in (
        (PG, RUNTIME / "postgresql/usr/lib/postgresql/16/bin"),
        (OLLAMA, RUNTIME / "ollama/bin/ollama"),
        (MODELS, RUNTIME / "models"),
        (CACHE, RUNTIME / "prep/npm-cache"),
    )):
        report("ATENÇÃO", "Runtime com caminhos substituídos; manifesto do pacote não cobre todos os overrides.")
    for rel in ("backend/requirements-offline.lock.txt", "backend/build-requirements-offline.lock.txt",
                "backend/.env.offline.example", "frontend/package-lock.json"):
        check((ROOT / rel).is_file(), "{} presente.".format(rel), "{} ausente.".format(rel))

    section("Configuração e portas")
    valid_lab = (LAB.is_absolute() and not any(c.isspace() for c in str(LAB))
                 and LAB.resolve() not in (ROOT, Path.home(), Path("/"))
                 and len(os.fsencode(str(LAB / "pgsock/.s.PGSQL.5432"))) < 108)
    check(valid_lab, "GB_LAB: {}".format(LAB),
          "GB_LAB precisa ser absoluto, privado, curto, sem espaços e diferente da raiz/home.")
    check(os.access(nearest_existing(LAB), os.W_OK | os.X_OK),
          "Diretório LAB gravável.", "Sem permissão para criar/escrever o LAB.")
    check(os.access(ROOT / "frontend", os.W_OK | os.X_OK),
          "Frontend gravável.", "Sem permissão para instalar dependências do frontend.")
    forbidden = [rel for rel in ("backend/.env", "frontend/.env", "frontend/.env.local") if (ROOT / rel).exists()]
    check(not forbidden, "Checkout sem .env real nos caminhos verificados.",
          "Configuração local encontrada: {}. Use o ZIP extraído limpo.".format(", ".join(forbidden)))
    venv = (LAB / "venv/bin/python").is_file()
    modules = (ROOT / "frontend/node_modules").is_dir()
    initialized = (LAB / "offline.env").is_file() and (LAB / "pgdata/PG_VERSION").is_file()
    already = venv and modules and initialized
    if already:
        report("INFO", "LAB já preparado; não repetir setup. Use up (ou health se já estiver ativo).")
    elif venv or modules or (LAB / "venv").exists() or (LAB / "offline.env").exists() or (LAB / "pgdata").exists():
        report("FALTA", "Preparação parcial ou LAB existente: confira setup antes de repetir; não apague dados.")
    else:
        report("OK", "LAB novo, pronto para a primeira preparação.")
    for service, key in (("API", "GB_API_PORT"), ("Frontend", "GB_WEB_PORT"), ("Ollama", "GB_OLLAMA_PORT")):
        port = int(os.environ[key])
        try:
            with socket.socket() as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind(("127.0.0.1", port))
            report("OK", "{}: porta {} disponível.".format(service, port))
        except OSError:
            report("ATENÇÃO" if already else "FALTA",
                   "{}: porta {} indisponível. Verifique {} ou use health se este LAB já estiver ativo.".format(service, port, key))

    section("PARECER FINAL")
    if failures:
        print("FALTA CORRIGIR: {} pendência(s) impeditiva(s).".format(len(failures)))
        for msg in failures:
            print("  - " + msg)
    else:
        print("OK! Pré-requisitos do workspace conferidos.")
        print("Próximo comando: bash scripts/offline/workspace.sh {}".format("up (ou health)" if already else "setup"))
    if warnings:
        print("ATENÇÃO: {} aviso(s):".format(len(warnings)))
        for msg in warnings:
            print("  - " + msg)
    print("Escopo: pré-flight; instalação, migrations, inferência e testes ainda não avaliados por este comando.")
    print("Nenhum serviço iniciado, pacote instalado ou acesso externo realizado.")
    return 2 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
