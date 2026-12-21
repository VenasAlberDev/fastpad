#!/usr/bin/env python3
"""Create a source ZIP with explicit, validated Unix permission metadata.

Contents: the files tracked by git (`git ls-files`), so local material such as `.claude/`,
`.claude/` (which holds `imagens_claude/`) and other `*.zip` never enters the archive. Commit new files before building.
Outside a git checkout (a tree extracted from this ZIP) it falls back to the folder, filtered.
"""
from __future__ import annotations

import argparse
import stat
import subprocess
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE_ROOT = f"{ROOT.name}/"
EXECUTABLES = {
    "install.sh", "tools/install-manual.sh", "tools/build-deb.sh", "uninstall.sh",
    "tools/tests-validate.sh",
    "debian/DEBIAN/postinst", "debian/DEBIAN/prerm", "debian/DEBIAN/postrm",
    "debian/usr/bin/fastpad-monitor",
    "debian/usr/bin/fastpad-config",
    "debian/usr/lib/fastpad/start-service.sh",
    "debian/usr/lib/fastpad/package-session-hook.sh",
}


# Fora de um checkout git (árvore extraída do próprio ZIP): a pasta inteira, sem o material local.
SKIPPED_PARTS = {".git", "__pycache__", ".pytest_cache", ".claude"}
SKIPPED_SUFFIXES = {".pyc", ".pyo", ".deb", ".buildinfo", ".changes", ".zip"}


def tracked_files() -> list[Path] | None:
    """Files tracked by git that exist in the working tree, or None outside a git checkout."""
    try:
        top = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "--show-toplevel"], check=True,
                             capture_output=True, text=True).stdout.strip()
        if Path(top).resolve() != ROOT:
            return None
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], check=True,
                             capture_output=True, text=True).stdout
    except (OSError, subprocess.CalledProcessError):
        return None
    return sorted(ROOT / name for name in out.split("\0") if name and (ROOT / name).is_file())


def tree_files() -> list[Path]:
    def included(path: Path) -> bool:
        rel = path.relative_to(ROOT)
        return (path.is_file() and not SKIPPED_PARTS.intersection(rel.parts)
                and path.suffix not in SKIPPED_SUFFIXES
                and rel.as_posix() != "dev/local-defaults.json")
    return sorted(p for p in ROOT.rglob("*") if included(p))


def expected_mode(rel: str, source_mode: int) -> int:
    # All shell scripts in the source tree are command-line entry points or
    # helpers; package launchers and Debian maintainer scripts are explicit.
    if rel.endswith(".sh") or rel in EXECUTABLES:
        return 0o755
    return stat.S_IMODE(source_mode) or 0o644


def main() -> int:
    parser = argparse.ArgumentParser(description="Gera o ZIP do código-fonte (arquivos do git).")
    parser.add_argument("output", type=Path, help="caminho do ZIP a criar")
    args = parser.parse_args()
    output = args.output.resolve()
    files = tracked_files()
    if files is None:
        print("Fora de um checkout git: usando a pasta, sem .claude/ e *.zip.")
        files = tree_files()
    if not files:
        raise SystemExit("source tree is empty")
    output.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=9) as archive:
        for path in files:
            rel = path.relative_to(ROOT).as_posix()
            source_mode = stat.S_IMODE(path.stat().st_mode)
            mode = expected_mode(rel, source_mode)
            if rel.endswith(".sh") or rel in EXECUTABLES:
                if mode != 0o755:
                    raise SystemExit(f"invalid executable mode: {rel}: {mode:o}")
            info = zipfile.ZipInfo(ARCHIVE_ROOT + rel)
            info.create_system = 3  # Unix
            info.external_attr = (stat.S_IFREG | mode) << 16
            info.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(info, path.read_bytes())

    # Validate the archive metadata independently of the source filesystem.
    with zipfile.ZipFile(output) as archive:
        bad = archive.testzip()
        if bad:
            raise SystemExit(f"ZIP CRC failure: {bad}")
        for info in archive.infolist():
            rel = info.filename[len(ARCHIVE_ROOT):]
            if rel.endswith(".sh") or rel in EXECUTABLES:
                actual = (info.external_attr >> 16) & 0o777
                kind = (info.external_attr >> 16) & 0o170000
                if actual != 0o755 or kind != stat.S_IFREG:
                    raise SystemExit(
                        f"ZIP executable metadata invalid: {rel}: "
                        f"type={kind:o}, mode={actual:o}"
                    )
    print(f"Source ZIP created and metadata validated: {output}")
    print(f"Files: {len(files)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
