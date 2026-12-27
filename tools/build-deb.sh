#!/bin/sh
set -eu

# Gera o .deb a partir do código-fonte. Sem listas de arquivos: todo .py de src/, com as
# subpastas, e todo arquivo de src/resources/ entram no pacote; módulo com "#!"
# na primeira linha é instalado executável (0755). Cada po/<idioma>.po vira locale/<idioma>/LC_MESSAGES/*.mo.
# A versão vem de tools/build-version.sh (a APP_VERSION, com a branch e o commit fora de uma versão oficial), é gravada no
# app_info.py do pacote e no control vira 1.0.0~beta.N.
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)"
APP_VERSION="$(/bin/sh "$ROOT/tools/build-version.sh")"
# Com "-" o dpkg consideraria 1.0.0-beta.1 maior que 1.0.0; "~" ordena antes. O mesmo vale para a beta 1.3.0b.
VERSION="$(printf '%s' "$APP_VERSION" | sed 's/-/~/; s/\([0-9]\)b$/\1~b/')"
PKG_ARCH="$(awk -F': *' '$1 == "Architecture" {print $2; exit}' "$ROOT/debian/DEBIAN/control")"
OUTPUT="${1:-$ROOT/miscellaneous/fastpad_${VERSION}_${PKG_ARCH}.deb}"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT HUP INT TERM

command -v dpkg-deb >/dev/null 2>&1 || { echo "Erro: dpkg-deb não encontrado." >&2; exit 1; }
[ -f "$ROOT/debian/DEBIAN/control" ] || { echo "Erro: metadados Debian ausentes." >&2; exit 1; }
[ -f "$ROOT/src/monitor_main.py" ] || { echo "Erro: monitor Python ausente." >&2; exit 1; }
[ -f "$ROOT/src/config_main.py" ] || { echo "Erro: configurador Python ausente." >&2; exit 1; }
grep -q '^Version:' "$ROOT/debian/DEBIAN/control" && {
    echo "Erro: debian/DEBIAN/control não deve ter Version (vem de APP_VERSION)." >&2; exit 1;
}
[ -x "$ROOT/debian/usr/lib/fastpad/package-session-hook.sh" ] || {
    echo "Erro: hook de ciclo de vida ausente ou sem permissão de execução." >&2; exit 1;
}
[ -x "$ROOT/debian/usr/lib/fastpad/start-service.sh" ] || {
    echo "Erro: helper de inicialização do serviço ausente ou sem permissão de execução." >&2; exit 1;
}

cp -a "$ROOT/debian/." "$STAGE/"
find "$STAGE" -type d -exec chmod g-s {} +
# O modo do pacote não depende do umask de quem fez o checkout (com 0002, os arquivos vêm 0664/0775):
# executável vira 0755, o resto 0644 e as pastas 0755.
find "$STAGE" -type d -exec chmod 0755 {} +
find "$STAGE" -type f -perm -u+x -exec chmod 0755 {} +
find "$STAGE" -type f ! -perm -u+x -exec chmod 0644 {} +
chmod 0755 "$STAGE/DEBIAN"
# Debian maintainer scripts must be executable (dpkg-deb rejects mode 0644).
for maintainer_script in preinst postinst prerm postrm config triggers; do
    if [ -f "$STAGE/DEBIAN/$maintainer_script" ]; then
        chmod 0755 "$STAGE/DEBIAN/$maintainer_script"
    fi
done
for maintainer_script in preinst postinst prerm postrm config; do
    if [ -f "$STAGE/DEBIAN/$maintainer_script" ]; then
        mode="$(stat -c '%a' "$STAGE/DEBIAN/$maintainer_script")"
        [ "$mode" = 755 ] || {
            echo "Erro: script mantenedor sem modo 0755 no staging: $maintainer_script ($mode)" >&2
            exit 1
        }
        sh -n "$STAGE/DEBIAN/$maintainer_script"
    fi
done
for helper in start-service.sh package-session-hook.sh; do
    mode="$(stat -c '%a' "$STAGE/usr/lib/fastpad/$helper")"
    [ "$mode" = 755 ] || {
        echo "Erro: helper sem modo 0755 no staging: $helper ($mode)" >&2
        exit 1
    }
done

# ZIP archives and some extraction tools do not preserve executable bits.
# The public /usr/bin entry points must always be executable in the .deb.
chmod 0755 "$STAGE/usr/bin/fastpad-monitor" "$STAGE/usr/bin/fastpad-config"
MODULES="$(cd "$ROOT/src" && find . -name __pycache__ -prune -o -type f -name '*.py' -print | sed 's|^\./||' | sort)"
while IFS= read -r module; do
    mode=0644
    [ "$(head -c 2 "$ROOT/src/$module")" = '#!' ] && mode=0755
    install -D -m "$mode" "$ROOT/src/$module" "$STAGE/usr/lib/fastpad/$module"
done <<EOF
$MODULES
EOF
sed -i "s/^APP_VERSION = .*/APP_VERSION = \"$APP_VERSION\"/" "$STAGE/usr/lib/fastpad/app_info.py"
RESOURCES="$(cd "$ROOT/src" && find resources -type f -print | sort)"
while IFS= read -r resource; do
    install -D -m 0644 "$ROOT/src/$resource" "$STAGE/usr/lib/fastpad/$resource"
done <<EOF
$RESOURCES
EOF
# Traduções (beta.12): os .mo vêm de po/ e não ficam no git; gerados em Python, sem depender do msgfmt.
command -v python3 >/dev/null 2>&1 || { echo "Erro: python3 não encontrado (gera as traduções)." >&2; exit 1; }
[ -f "$ROOT/po/pt_BR.po" ] || { echo "Erro: tradução po/pt_BR.po ausente." >&2; exit 1; }
python3 "$ROOT/tools/translations.py" compile "$STAGE/usr/lib/fastpad/locale" >/dev/null
find "$STAGE/usr/lib/fastpad/locale" -type d -exec chmod 0755 {} +
find "$STAGE/usr/lib/fastpad/locale" -type f -exec chmod 0644 {} +
TRANSLATIONS="$(cd "$ROOT/po" && find . -maxdepth 1 -name '*.po' -print | sed 's|^\./||; s|\.po$||' | sort | \
    sed 's|.*|locale/&/LC_MESSAGES/fastpad.mo|')"
# Fonte única: o README do pacote é o da raiz.
install -D -m 0644 "$ROOT/README.md" \
    "$STAGE/usr/share/doc/fastpad/README.md"

# dpkg's Installed-Size is expressed in KiB. Compute it from the uncompressed
# payload rather than leaving APT to display an empty/zero-size estimate.
# Version logo depois de Package, como estava no control.
awk -v version="$VERSION" '{ print } /^Package:/ { print "Version: " version }' \
    "$STAGE/DEBIAN/control" > "$STAGE/DEBIAN/control.tmp"
mv "$STAGE/DEBIAN/control.tmp" "$STAGE/DEBIAN/control"

INSTALLED_SIZE="$(du -sk --exclude=DEBIAN "$STAGE" | awk '{print $1}')"
CONTROL_FILE="$STAGE/DEBIAN/control"
CONTROL_TMP="$STAGE/DEBIAN/control.tmp"
awk -v size="$INSTALLED_SIZE" '
    BEGIN { inserted = 0 }
    /^Installed-Size:/ {
        if (!inserted) print "Installed-Size: " size
        inserted = 1
        next
    }
    /^Architecture:/ {
        print
        if (!inserted) {
            print "Installed-Size: " size
            inserted = 1
        }
        next
    }
    { print }
    END {
        if (!inserted) print "Installed-Size: " size
    }
' "$CONTROL_FILE" > "$CONTROL_TMP"
mv "$CONTROL_TMP" "$CONTROL_FILE"

mkdir -p "$(dirname -- "$OUTPUT")"
rm -f "$OUTPUT"
dpkg-deb --build --root-owner-group "$STAGE" "$OUTPUT" >/dev/null

# Read the archive listing once. Do not pipe dpkg-deb into grep -q: grep may
# exit early after a match and cause dpkg-deb/tar to print a misleading SIGPIPE.
CONTENTS="$STAGE/package-contents.txt"
dpkg-deb --contents "$OUTPUT" > "$CONTENTS"

[ "$(dpkg-deb -f "$OUTPUT" Package)" = fastpad ] || {
    echo "Erro: pacote gerado com nome inesperado." >&2; exit 1;
}
[ "$(dpkg-deb -f "$OUTPUT" Version)" = "$VERSION" ] || {
    echo "Erro: versão do pacote não corresponde à do tools/build-version.sh." >&2; exit 1;
}
INSTALLED_SIZE_CHECK="$(dpkg-deb -f "$OUTPUT" Installed-Size)"
case "$INSTALLED_SIZE_CHECK" in
    ''|*[!0-9]*|0)
        echo "Erro: Installed-Size ausente ou inválido no pacote Debian." >&2
        rm -f "$OUTPUT"
        exit 1
        ;;
esac
for executable in ./usr/bin/fastpad-monitor ./usr/bin/fastpad-config; do
    if ! grep -E "^-rwxr-xr-x[[:space:]].*$executable$" "$CONTENTS" >/dev/null; then
        echo "Erro: entry point não executável no pacote: $executable" >&2
        rm -f "$OUTPUT"
        exit 1
    fi
done

for path in \
    ./usr/bin/fastpad-monitor \
    ./usr/bin/fastpad-config \
    ./usr/lib/fastpad/package-session-hook.sh \
    ./usr/lib/fastpad/start-service.sh \
    ./usr/lib/systemd/user/fastpad.service \
    ./etc/xdg/autostart/fastpad-autostart.desktop \
    ./usr/share/applications/fastpad-config.desktop; do
    if ! grep -F -- "$path" "$CONTENTS" >/dev/null; then
        echo "Erro: arquivo obrigatório ausente do pacote: $path" >&2
        rm -f "$OUTPUT"
        exit 1
    fi
done
while IFS= read -r source; do
    path="./usr/lib/fastpad/$source"
    if ! grep -F -- "$path" "$CONTENTS" >/dev/null; then
        echo "Erro: arquivo de src/ ausente do pacote: $path" >&2
        rm -f "$OUTPUT"
        exit 1
    fi
done <<EOF
$MODULES
$RESOURCES
$TRANSLATIONS
EOF

chmod 0644 "$OUTPUT"
echo "Pacote criado e validado: $OUTPUT"
echo "Package: $(dpkg-deb -f "$OUTPUT" Package)"
echo "Version: $(dpkg-deb -f "$OUTPUT" Version)"
echo "Architecture: $(dpkg-deb -f "$OUTPUT" Architecture)"
