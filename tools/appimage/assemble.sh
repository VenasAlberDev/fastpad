#!/bin/sh
# Monta o AppImage dentro do contêiner Ubuntu 22.04; quem chama é o tools/build-appimage.sh.
# /in: o .deb do FastPad, os arquivos desta pasta, o appimagetool e o runtime. /out: o resultado.
set -eu
[ -f /in/fastpad.deb ] || { echo "Erro: rode pelo tools/build-appimage.sh." >&2; exit 1; }
APPDIR=/tmp/FastPad.AppDir
ARCH_LIB=usr/lib/x86_64-linux-gnu

mkdir -p "$APPDIR/$ARCH_LIB" "$APPDIR/usr/bin" "$APPDIR/bin" "$APPDIR/usr/share/icons" "$APPDIR/usr/share/applications"
# Só o programa: serviço, autostart, regra udev e polkit do pacote apontam para /usr e não valem aqui.
dpkg-deb -x /in/fastpad.deb /tmp/deb
cp -a /tmp/deb/usr/lib/fastpad "$APPDIR/usr/lib/fastpad"
cp /tmp/deb/usr/lib/systemd/user/fastpad.service "$APPDIR/usr/lib/fastpad/"
cp /tmp/deb/etc/xdg/autostart/fastpad-autostart.desktop "$APPDIR/usr/lib/fastpad/"
cp -a /tmp/deb/usr/share/icons/hicolor "$APPDIR/usr/share/icons/"

# Os arquivos dos pacotes que não são só bibliotecas; as bibliotecas vêm depois, pelo ldd.
for package in $(dpkg-query -W -f '${Package}\n' 'python3*' 'libpython3*' 'gir1.2-*') \
    adwaita-icon-theme hicolor-icon-theme gsettings-desktop-schemas libgtk-3-common libgdk-pixbuf-2.0-0 librsvg2-common \
    libcanberra0 libcanberra-pulse; do
    dpkg-query -W -f '${Status}' "$package" 2>/dev/null | grep -q 'ok installed' || continue
    dpkg -L "$package" | while IFS= read -r path; do
        case "$path" in
            /usr/share/doc/*|/usr/share/man/*|/usr/share/lintian/*|/usr/share/bug/*|/usr/share/mime/*|/usr/share/applications/*) continue ;;
            */test/*|*/ensurepip/*|/usr/share/python3/*|*/Adwaita/cursors/*|*/sitecustomize.py) continue ;;
            /usr/bin/python3|/usr/bin/python3.*|/usr/lib/*|/usr/share/*) ;;
            *) continue ;;
        esac
        [ -d "$path" ] && [ ! -L "$path" ] && continue
        [ -e "$path" ] || continue
        mkdir -p "$APPDIR$(dirname "$path")"
        cp -a "$path" "$APPDIR$path"
    done
done
# Sem a base de tipos de arquivo, o GTK não reconhece nem os ícones dele, e a janela fecha com erro (visto no Fedora e no
# Arch sem o shared-mime-info).
mkdir -p "$APPDIR/usr/share/mime"
cp /usr/share/mime/mime.cache /usr/share/mime/magic /usr/share/mime/globs2 "$APPDIR/usr/share/mime/"
cp /usr/bin/xdotool /usr/bin/wmctrl /usr/bin/xwininfo "$APPDIR/usr/bin/"

# Do sistema de quem usa: a libc e o que conversa com o driver de vídeo, as fontes e o servidor X
# (a mesma ideia da lista de exclusão do projeto AppImage). A libexpat vai junto: o Python do Ubuntu usa uma função que a do
# Debian 12 não tem.
SYSTEM_LIBS='^(ld-linux.*|lib(c|m|dl|rt|pthread|resolv|util|nsl|anl|stdc\+\+|gcc_s|z|udev|X11|xcb|fontconfig|freetype|harfbuzz|GL|EGL|GLX|GLdispatch|OpenGL|drm|gbm|nvidia-ml))\.so'
cp -L "/$ARCH_LIB"/libgtk-3.so.0 "/$ARCH_LIB"/libgdk-3.so.0 "/$ARCH_LIB"/libgirepository-1.0.so.1 \
    "/$ARCH_LIB"/libcinnamon-menu-3.so.0 "$APPDIR/$ARCH_LIB/"
# As que o programa abre por ctypes: ninguém as liga, então o ldd não as acha.
OPENED="$(python3 /in/opened_libraries.py "$APPDIR/usr/lib/fastpad")"
for name in $OPENED; do
    printf '%s\n' "$name" | grep -Eq "$SYSTEM_LIBS" && continue
    library="$(find "/$ARCH_LIB" -maxdepth 1 \( -name "$name" -o -name "$name.[0-9]" -o -name "$name.[0-9][0-9]" \) | sort | tail -n 1)"
    [ -n "$library" ] || { echo "Erro: o programa abre $name, que falta no contêiner; ponha o pacote dela no Containerfile." >&2; exit 1; }
    [ -e "$APPDIR/$ARCH_LIB/$(basename "$library")" ] || cp -L "$library" "$APPDIR/$ARCH_LIB/"
done
find "$APPDIR" -type f \( -name '*.so*' -o -path '*/usr/bin/*' \) -exec ldd {} \; 2>/dev/null \
    | awk '$2 == "=>" && $3 ~ /^\// {print $3}' | sort -u | while IFS= read -r library; do
    name="$(basename "$library")"
    printf '%s\n' "$name" | grep -Eq "$SYSTEM_LIBS" && continue
    [ -e "$APPDIR/$ARCH_LIB/$name" ] || cp -L "$library" "$APPDIR/$ARCH_LIB/$name"
done

# A libcanberra só procura o driver de som em /usr/lib, que pode não tê-lo; sem a pasta, ela o acha pelo LD_LIBRARY_PATH
# do AppRun. O texto novo é mais curto e o resto vira zeros: o tamanho do arquivo não muda.
python3 - "$APPDIR/$ARCH_LIB/$(basename "$(readlink -f "/$ARCH_LIB/libcanberra.so.0")")" <<'PY'
import pathlib, sys
library = pathlib.Path(sys.argv[1])
old, new = b"/usr/lib/x86_64-linux-gnu/libcanberra-0.30/libcanberra-%s\0", b"libcanberra-%s\0"
data = library.read_bytes()
if data.count(old) != 1:
    sys.exit("Erro: a libcanberra mudou; reveja onde ela procura o driver de som.")
library.write_bytes(data.replace(old, new.ljust(len(old), b"\0")))
PY

# O caminho de montagem muda a cada execução: o cache dos carregadores de imagem guarda só o nome do arquivo, achado
# pelo LD_LIBRARY_PATH do AppRun.
"/$ARCH_LIB/gdk-pixbuf-2.0/gdk-pixbuf-query-loaders" | sed 's|^"/.*/\([^/]*\.so\)"|"\1"|' \
    > "$APPDIR/$ARCH_LIB/gdk-pixbuf-2.0/2.10.0/loaders.cache"
"/$ARCH_LIB/glib-2.0/glib-compile-schemas" "$APPDIR/usr/share/glib-2.0/schemas"
mkdir -p "$APPDIR/$ARCH_LIB/empty"
: > "$APPDIR/$ARCH_LIB/empty/immodules.cache"

PYTHON="$(basename "$(readlink -f /usr/bin/python3)")"
install -m 0644 /in/sitecustomize.py "$APPDIR/usr/lib/$PYTHON/sitecustomize.py"
# A montagem é só de leitura: o bytecode vai pronto, para o programa não compilar tudo a cada abertura.
"$PYTHON" -m compileall -q --invalidation-mode unchecked-hash -s "$APPDIR" "$APPDIR/usr/lib/$PYTHON" \
    "$APPDIR/usr/lib/python3" "$APPDIR/usr/lib/fastpad"

install -m 0755 /in/AppRun "$APPDIR/AppRun"
install -m 0755 /in/service.sh "$APPDIR/usr/lib/fastpad/appimage-service.sh"
for name in monitor config; do
    install -m 0755 /in/sibling.sh "$APPDIR/bin/fastpad-$name"
done
# Sem a opção: quem instala um AppImage (Gear Lever) troca só o programa do Exec, e o arquivo sem argumentos já abre o Launcher.
sed -e '/^X-AppInstall-Package=/d' -e 's/^Exec=.*/Exec=fastpad-monitor/' \
    /tmp/deb/usr/share/applications/fastpad-config.desktop > "$APPDIR/fastpad.desktop"
cp "$APPDIR/fastpad.desktop" "$APPDIR/usr/share/applications/fastpad.desktop"
cp "$APPDIR/usr/share/icons/hicolor/scalable/apps/fastpad.svg" "$APPDIR/fastpad.svg"
ln -s fastpad.svg "$APPDIR/.DirIcon"
desktop-file-validate "$APPDIR/fastpad.desktop"

cd /out
export VERSION ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1
install -m 0755 /in/appimagetool /tmp/appimagetool
/tmp/appimagetool --no-appstream --runtime-file /in/runtime ${UPDATE_INFO:+-u "$UPDATE_INFO"} \
    "$APPDIR" "FastPad-$VERSION-x86_64.AppImage"
# No podman sem root, o root do contêiner já é o usuário.
[ "$ENGINE" = podman ] || chown "$OWNER" /out/*
