#!/usr/bin/env python3
"""Usa a tela de bloqueio desta pasta na sessão atual, sem instalar nada, até Ctrl+C.

Uso: python3 tools/lock-try.py      e depois bloqueie a tela do jeito de sempre.
A senha é a de verdade: quem a confere é o bloqueio do Cinnamon, que continua embaixo.
"""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))


def main():
    if len(sys.argv) > 1:
        sys.exit(__doc__)
    import translations
    version = subprocess.run([ROOT / "tools/build-version.sh"], capture_output=True, text=True).stdout.strip()
    with tempfile.TemporaryDirectory(prefix="fastpad-lock-") as folder:
        translations.compile_all(Path(folder))
        print(f"Versão: {version}\nPode bloquear a tela. Ctrl+C aqui encerra.", flush=True)
        try:
            return subprocess.run([sys.executable, ROOT / "src/lock_main.py"],
                                  env=dict(os.environ, FASTPAD_LOCALE_DIR=folder)).returncode
        except KeyboardInterrupt:
            return 0


if __name__ == "__main__":
    sys.exit(main())
