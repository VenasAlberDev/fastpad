#!/usr/bin/env python3
"""Regression tests for Unix executable modes in the distributed source ZIP."""
from __future__ import annotations

import os
import stat
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

def check_source_zip(archive_path: Path):
    with zipfile.ZipFile(archive_path) as archive:
        assert archive.testzip() is None, "ZIP CRC/integrity failure"
        infos = {i.filename.split("/", 1)[-1]: i for i in archive.infolist()}
        expected = {
            "install.sh", "tools/install-manual.sh", "tools/build-deb.sh", "uninstall.sh",
            "tools/tests-validate.sh",
            "debian/DEBIAN/postinst", "debian/DEBIAN/prerm",
            "debian/DEBIAN/postrm",
            "debian/usr/bin/fastpad-monitor",
            "debian/usr/bin/fastpad-config",
            "debian/usr/lib/fastpad/start-service.sh",
            "debian/usr/lib/fastpad/package-session-hook.sh",
        }
        expected.update(name for name in infos if name.endswith(".sh"))
        missing = expected - infos.keys()
        assert not missing, f"missing executable files from ZIP: {sorted(missing)}"
        for name in sorted(expected):
            info = infos[name]
            mode = (info.external_attr >> 16) & 0o777
            kind = (info.external_attr >> 16) & 0o170000
            assert info.create_system == 3, f"not Unix metadata: {name}"
            assert kind == stat.S_IFREG, f"not a regular file: {name}"
            assert mode == 0o755, f"wrong ZIP mode for {name}: {mode:04o}"

        with tempfile.TemporaryDirectory(prefix="gpl-zip-extract-") as tmp:
            subprocess.run(["unzip", "-q", str(archive_path), "-d", tmp], check=True)
            extracted_root = Path(tmp) / archive.namelist()[0].split("/", 1)[0]
            for name in sorted(expected):
                path = extracted_root / name
                mode = stat.S_IMODE(path.stat().st_mode)
                assert mode == 0o755, f"wrong extracted mode for {name}: {mode:04o}"
                if name.endswith(".sh"):
                    subprocess.run(["bash", "-n", str(path)], check=True)
            # The installer must invoke the builder through its interpreter as a
            # defensive measure, while both files remain executable in the ZIP.
            installer = (extracted_root / "install.sh").read_text()
            assert '/bin/sh "$ROOT/tools/build-deb.sh" "$DEB"' in installer

    print(f"OK: ZIP metadata, extraction modes and shell syntax ({len(expected)} executables).")


def _source_zip_fixture():
    import pytest

    @pytest.fixture(scope="module")
    def source_zip(tmp_path_factory) -> Path:
        """ZIP gerado agora por tools/build-source-zip.py; SOURCE_ZIP confere um ZIP já pronto."""
        given = os.environ.get("SOURCE_ZIP")
        if given:
            return Path(given).resolve()
        output = tmp_path_factory.mktemp("source-zip") / "fastpad-src.zip"
        root = Path(__file__).resolve().parents[2]
        subprocess.run([sys.executable, str(root / "tools/build-source-zip.py"), str(output)],
                       check=True, capture_output=True)
        return output

    return source_zip


if "pytest" in sys.modules:
    source_zip = _source_zip_fixture()


def test_source_zip(source_zip):
    check_source_zip(source_zip)
