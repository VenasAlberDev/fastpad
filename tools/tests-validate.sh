#!/bin/sh
# Validação completa: sintaxe Python e Shell, e a suíte inteira pelo pytest (tools/run-tests.py),
# que inclui o .deb e o ZIP do código-fonte temporários (tests/system/test_deb_build.py,
# tests/system/test_zip_permissions.py) e as asserções que antes ficavam aqui
# (tests/unit/test_source_validate_inline.py).
# Argumentos extras vão para o pytest, por exemplo: tools/tests-validate.sh -- -m "not slow".
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT HUP INT TERM
# Bytecode só no diretório temporário, nunca no repositório.
export PYTHONPYCACHEPREFIX="$TMP/pycache"
export PYTHONDONTWRITEBYTECODE=1

python3 -m compileall -q "$ROOT/src" "$ROOT/tests" "$ROOT/tools"

# sh -n em todo script de shell do repositório e nos scripts do pacote Debian.
find "$ROOT" \( -path "$ROOT/.git" -o -path "$ROOT/dev/worktrees" \) -prune -o -type f \( -name '*.sh' \
    -o -path "$ROOT/debian/DEBIAN/preinst" -o -path "$ROOT/debian/DEBIAN/postinst" \
    -o -path "$ROOT/debian/DEBIAN/prerm" -o -path "$ROOT/debian/DEBIAN/postrm" \
    -o -path "$ROOT/debian/DEBIAN/config" \) \
    -exec sh -c 'for f; do sh -n "$f" || exit 1; done; printf "%s\n" "$@" >> "$0"' "$TMP/sh-checked" {} +
for script in install.sh tools/install-manual.sh tools/build-deb.sh uninstall.sh \
    debian/DEBIAN/postinst debian/DEBIAN/prerm debian/DEBIAN/postrm \
    debian/usr/lib/fastpad/start-service.sh \
    debian/usr/lib/fastpad/package-session-hook.sh; do
    grep -Fx "$ROOT/$script" "$TMP/sh-checked" >/dev/null || { echo "sh -n não conferiu $script" >&2; exit 1; }
done
echo "OK: sintaxe de $(wc -l < "$TMP/sh-checked") scripts de shell."

python3 "$ROOT/tools/run-tests.py" "$@"
printf '%s\n' 'Validação concluída: Python, Shell, suíte pytest (GUI no Xvfb), .deb e ZIP temporários.'
