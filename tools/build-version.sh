#!/bin/sh
# Diz a versão que o pacote montado desta árvore leva (tools/build-deb.sh e tools/install-manual.sh a gravam na cópia
# instalada de app_info.py, sem mexer em src/).
# Oficial, só a APP_VERSION: na main, no commit da etiqueta X.Y.Z (ou vX.Y.Z) e fora de um checkout git (ZIP).
# De desenvolvimento, em qualquer outro commit: X.Y.Z+<branch>.<nº de commits>.<commit>, por exemplo
# 1.1.0+sons.412.241e9e7, com ".dirty" no fim se houver mudança por commitar no que vai para o pacote.
# O "+" ordena no dpkg depois da X.Y.Z, da qual ela partiu, e antes da versão seguinte; o número de commits faz a
# mais nova da mesma branch ser a maior.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)"
APP_VERSION="$(sed -n 's/^APP_VERSION = "\([^"]*\)"$/\1/p' "$ROOT/src/app_info.py")"
case "$APP_VERSION" in
    [0-9]*.[0-9]*.[0-9]*) ;;
    *) echo "Erro: APP_VERSION não encontrada em src/app_info.py." >&2; exit 1 ;;
esac
official() { printf '%s\n' "$APP_VERSION"; exit 0; }

# Uma árvore sem git, dentro da pasta de outro projeto com git, não é um checkout do FastPad.
TOP="$(git -C "$ROOT" rev-parse --show-toplevel 2>/dev/null)" || official
[ "$TOP" = "$ROOT" ] || official
COMMIT="$(git -C "$ROOT" rev-parse --short=7 HEAD 2>/dev/null)" || official
BRANCH="$(git -C "$ROOT" symbolic-ref --quiet --short HEAD || echo detached)"
CHANGES="$(git -C "$ROOT" status --porcelain -- src po debian)"
if [ -z "$CHANGES" ]; then
    [ "$BRANCH" != main ] || official
    git -C "$ROOT" tag --points-at HEAD | grep -Fxq -e "$APP_VERSION" -e "v$APP_VERSION" && official
fi
# O dpkg só aceita letras, números e poucos sinais: o resto vira ponto.
NAME="$(printf '%s' "${BRANCH#feature/}" | LC_ALL=C tr -c 'A-Za-z0-9' '.')"
printf '%s+%s.%s.%s%s\n' "$APP_VERSION" "$NAME" "$(git -C "$ROOT" rev-list --count HEAD)" "$COMMIT" \
    "${CHANGES:+.dirty}"
