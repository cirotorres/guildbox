"""Local export of reviewed source and, explicitly, the candidate offline runtime."""
import argparse
import os
import subprocess
import tarfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXCLUDED_DIRS = {
    ".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache",
    ".ruff_cache", "dist", "local-documents", "pgdata", "storage",
}


def source_files() -> list[Path]:
    raw = subprocess.check_output(
        ["git", "ls-files", "-z", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
    )
    result = []
    for name in sorted(set(os.fsdecode(p) for p in raw.split(b"\0") if p)):
        rel = Path(name)
        path = ROOT / rel
        if any(part in EXCLUDED_DIRS for part in rel.parts):
            continue
        if path.name.startswith(".env") and not path.name.endswith(".example"):
            continue
        if rel.parts[0] == "runtime":
            continue
        if path.suffix.lower() in {".pem", ".key", ".p12", ".pfx", ".sqlite", ".db", ".log"}:
            raise SystemExit(f"Review potentially sensitive source: {rel}")
        if path.is_symlink() or not path.is_file():
            raise SystemExit(f"Unexpected source file: {rel}")
        result.append(rel)
    return result


def runtime_files() -> list[Path]:
    runtime = ROOT / "runtime"
    manifest = runtime / "SHA256SUMS"
    if not manifest.is_file():
        raise SystemExit("Runtime manifest absent; prepare and verify first.")
    allowed = {"ollama", "postgresql", "models", "prep", "licenses", "vendor",
               "PROVENANCE.md", "SHA256SUMS"}
    if {p.name for p in runtime.iterdir()} - allowed:
        raise SystemExit("Unexpected runtime entries; review before export.")
    subprocess.run(["sha256sum", "--quiet", "-c", "SHA256SUMS"], cwd=runtime, check=True)
    files = []
    for path in sorted(runtime.rglob("*")):
        if path.is_symlink():
            if not path.resolve().is_relative_to(runtime.resolve()):
                raise SystemExit(f"External runtime link: {path.name}")
        elif not path.is_file():
            continue
        files.append(path.relative_to(ROOT))
    expected = {line.split("  ", 1)[1] for line in manifest.read_text().splitlines()}
    actual = {str(p.relative_to("runtime")) for p in files
              if not (ROOT / p).is_symlink() and p.name != "SHA256SUMS"}
    if actual != expected:
        raise SystemExit("Runtime contents differ from manifest; review required.")
    return files


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--include-runtime", action="store_true",
                        help="Use only after upload and redistribution review.")
    parser.add_argument("--list", action="store_true")
    args = parser.parse_args()
    paths = source_files()
    if args.include_runtime:
        paths += runtime_files()
    size = sum((ROOT / p).stat().st_size for p in paths if not (ROOT / p).is_symlink())
    print(f"Files: {len(paths)}; raw bytes: {size}")
    if args.list:
        for p in paths:
            print(p)
        return
    if args.output is None:
        parser.error("--output or --list required")
    out = args.output.resolve()
    if out.is_relative_to(ROOT) or not out.name.endswith((".tar.gz", ".zip")):
        parser.error("output must be .zip or .tar.gz outside the repository")
    # Exclusive creation. No .git, untracked ignored environments or DB.
    with out.open("xb") as raw:
        if out.name.endswith(".zip"):
            # ZIP stores regular copies of the two verified relative library links.
            # Preserve Unix modes via ZipInfo; avoid spending CPU compressing GGUF.
            with zipfile.ZipFile(raw, "w", allowZip64=True, compresslevel=3) as archive:
                for p in paths:
                    compression = (zipfile.ZIP_STORED if p.parts[:3] == ("runtime", "models", "blobs")
                                   else zipfile.ZIP_DEFLATED)
                    archive.write(ROOT / p, f"guildbox/{p}", compress_type=compression)
        else:
            with tarfile.open(fileobj=raw, mode="w:gz", compresslevel=3) as archive:
                for p in paths:
                    archive.add(ROOT / p, arcname=f"guildbox/{p}", recursive=False)
    print(f"Created {out.name}: {out.stat().st_size} bytes")
    print("Review contents, secrets, third-party licenses and upload limits before sharing.")


if __name__ == "__main__":
    main()
