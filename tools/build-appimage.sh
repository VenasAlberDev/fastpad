#!/bin/sh
# Gera o AppImage (x86_64) e o .zsync dele. O conteúdo do FastPad é o do .deb (tools/build-deb.sh); o Python, o GTK 3 e as
# demais dependências vêm do Ubuntu 22.04, num contêiner (podman ou docker), para rodar também em sistemas mais antigos.
# Uso: tools/build-appimage.sh [--update-info] [PASTA]   (padrão: miscellaneous/)
#
# Atualização pelo Gear Lever, AppImageUpdate e parecidos: o AppImage oficial leva o endereço da última release do GitHub;
# a release precisa ter o .AppImage e o .AppImage.zsync gerados aqui. A versão de desenvolvimento não o leva, porque a
# release publicada, mais antiga, apareceria como atualização; `--update-info` o põe assim mesmo, para teste.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd -P)"
IMAGE=fastpad-appimage-base        # local: o Ubuntu 22.04 com as dependências (tools/appimage/Containerfile)
UPDATE_INFO="gh-releases-zsync|VenasAlberDev|fastpad|latest|FastPad-*-x86_64.AppImage.zsync"
TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage"
TOOL_SHA256=ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
RUNTIME_URL="https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64"
RUNTIME_SHA256=2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d

FORCE_UPDATE_INFO=0
if [ "${1:-}" = --update-info ]; then FORCE_UPDATE_INFO=1; shift; fi
OUTPUT="${1:-$ROOT/miscellaneous}"
mkdir -p "$OUTPUT"
OUTPUT="$(CDPATH= cd -- "$OUTPUT" && pwd -P)"

ENGINE="$(command -v podman || command -v docker)" || { echo "Erro: podman ou docker não encontrado." >&2; exit 1; }
command -v curl >/dev/null 2>&1 || { echo "Erro: curl não encontrado." >&2; exit 1; }

VERSION="$(/bin/sh "$ROOT/tools/build-version.sh")"
case "$VERSION" in *[~+]*) [ "$FORCE_UPDATE_INFO" -eq 1 ] || UPDATE_INFO="" ;; esac

WORK="$(mktemp -d)"
trap 'rm -rf "${WORK:?}"' EXIT HUP INT TERM
mkdir "$WORK/in" "$WORK/out"

# As duas ferramentas ficam guardadas entre uma montagem e outra; a soma é conferida sempre. O download vai para a pasta
# temporária e só entra na guardada depois de conferido.
CACHE="${XDG_CACHE_HOME:-$HOME/.cache}/fastpad-build"
mkdir -p "$CACHE"
fetch() {
    if ! echo "$3  $CACHE/$1" | sha256sum --check --status 2>/dev/null; then
        curl -fsSL --retry 3 -o "$WORK/$1" "$2"
        echo "$3  $WORK/$1" | sha256sum --check --status || {
            echo "Erro: soma SHA-256 inesperada em $2" >&2; exit 1; }
        cp "$WORK/$1" "$CACHE/$1"
    fi
    cp "$CACHE/$1" "$WORK/in/$1"
}
fetch appimagetool "$TOOL_URL" "$TOOL_SHA256"
fetch runtime "$RUNTIME_URL" "$RUNTIME_SHA256"

/bin/sh "$ROOT/tools/build-deb.sh" "$WORK/in/fastpad.deb" >/dev/null
for part in AppRun assemble.sh opened_libraries.py service.sh sibling.sh sitecustomize.py; do cp "$ROOT/tools/appimage/$part" "$WORK/in/"; done

# A imagem com as dependências fica guardada para a próxima montagem; na versão oficial é refeita, com os pacotes do dia.
FRESH="--pull --no-cache"
case "$VERSION" in *[~+]*) FRESH="" ;; esac
mkdir "$WORK/base"
cp "$ROOT/tools/appimage/Containerfile" "$WORK/base/Dockerfile"
nice -n 19 "$ENGINE" build -q $FRESH -t "$IMAGE" "$WORK/base" >/dev/null

# O contêiner só enxerga estas duas pastas temporárias. Ele roda fora do grupo de CPU de quem chamou (o tools/run-limited.py
# não o alcança): por isso o teto próprio, metade dos núcleos, com a menor prioridade.
CPUS=$(( ($(nproc) + 1) / 2 ))
nice -n 19 "$ENGINE" run --rm --cpus="$CPUS" -v "$WORK/in:/in:ro,Z" -v "$WORK/out:/out:Z" \
    -e VERSION="$VERSION" -e UPDATE_INFO="$UPDATE_INFO" -e OWNER="$(id -u):$(id -g)" -e ENGINE="$(basename "$ENGINE")" \
    --network=none "$IMAGE" /bin/sh /in/assemble.sh

NAME="FastPad-$VERSION-x86_64.AppImage"
for file in "$NAME" ${UPDATE_INFO:+"$NAME.zsync"}; do
    [ -s "$WORK/out/$file" ] || { echo "Erro: $file não foi gerado." >&2; exit 1; }
    cp "$WORK/out/$file" "$OUTPUT/$file"
done
chmod 0755 "$OUTPUT/$NAME"
echo "AppImage criado: $OUTPUT/$NAME ($(du -h "$OUTPUT/$NAME" | cut -f1))"
echo "Atualização: ${UPDATE_INFO:-sem endereço (versão de desenvolvimento)}"
