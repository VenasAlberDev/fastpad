#!/bin/sh
# fastpad-monitor e fastpad-config dentro do AppImage: é por estes nomes que um processo do FastPad abre o outro
# (system/instance.py). Abre pelo arquivo .AppImage, com montagem própria: a de quem chamou some quando ele sai.
set -eu
PROGRAM="$(basename -- "$0")"
if [ -n "${APPIMAGE:-}" ]; then exec "$APPIMAGE" "${PROGRAM#fastpad-}" "$@"; fi
exec "$(dirname -- "$0")/../AppRun" "${PROGRAM#fastpad-}" "$@"
