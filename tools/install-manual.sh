#!/bin/sh
# Manual fallback for Linux systems without APT/DPKG. Every copied path is
# recorded in a manifest consumed by uninstall.sh (copied to $LIB/uninstall.sh).
# Sem listas: todo .py de src/ (com as subpastas), todo arquivo de src/resources/ e a tradução
# compilada de cada po/*.po são instalados e registrados no manifesto; módulo com
# "#!" na primeira linha fica executável (0755), como no .deb.
# DESTDIR (só para testes e empacotadores): grava tudo sob esse diretório, não exige root e não
# mexe no sistema (serviço, caches, diagnóstico); os caminhos escritos nos arquivos e no manifesto
# continuam os finais.
set -eu
# Idioma das mensagens, o mesmo que o programa usa: o primeiro definido de LANGUAGE, LC_ALL,
# LC_MESSAGES e LANG. Português quando começa por "pt"; inglês em qualquer outro caso. O mesmo
# trecho vai para o start-service.sh gerado abaixo. msg INGLÊS PORTUGUÊS: o texto no idioma do sistema.
SNIPPET='case "${LANGUAGE:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pt*) GL_PT=1 ;; *) GL_PT=0 ;; esac
msg() { if [ "$GL_PT" -eq 1 ]; then printf "%s" "$2"; else printf "%s" "$1"; fi; }
'
eval "$SNIPPET"
ROOT="${1:-}"
[ -n "$ROOT" ] && [ -d "$ROOT/src" ] || { echo "$(msg "Usage: sudo tools/install-manual.sh /path/to/fastpad" "Uso: sudo tools/install-manual.sh /caminho/para/fastpad")" >&2; exit 2; }
ROOT="$(CDPATH= cd -- "$ROOT" && pwd)"
DESTDIR="${DESTDIR:-}"
if [ -z "$DESTDIR" ]; then
    [ "$(id -u)" -eq 0 ] || { echo "$(msg "This helper must be run with sudo." "Este helper precisa ser executado pelo sudo.")" >&2; exit 1; }
fi
D="$DESTDIR"

PREFIX=/usr/local
LIB="$PREFIX/lib/fastpad"
BIN="$PREFIX/bin"
SHARE="$PREFIX/share/fastpad"
MANIFEST="$SHARE/install-manifest.txt"
PYTHON="$(command -v python3 || true)"
[ -n "$PYTHON" ] || { echo "$(msg "ERROR: python3 not found." "ERRO: python3 não encontrado.")" >&2; exit 1; }
SYSTEMD_AVAILABLE=0
if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
    SYSTEMD_AVAILABLE=1
fi

OS_ID=unknown
OS_NAME=unknown
if [ -r /etc/os-release ]; then . /etc/os-release; OS_ID=${ID:-unknown}; OS_NAME=${PRETTY_NAME:-${NAME:-unknown}}; fi
echo "FastPad: $(msg "manual installation on $OS_NAME (ID=$OS_ID)." "instalação manual em $OS_NAME (ID=$OS_ID).")"

if ! "$PYTHON" - <<'PY'
import gi
gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
from gi.repository import Gdk, Gtk
import evdev, pyudev
assert Gtk.get_major_version() == 3
PY
then
    echo "$(msg "ERROR: graphics/input dependencies missing. Install the equivalents for your distribution:" "ERRO: dependências gráficas/de entrada ausentes. Instale os equivalentes da sua distribuição:")" >&2
    case "$OS_ID" in
        fedora) echo "  sudo dnf install python3 python3-gobject gtk3 python3-evdev python3-pyudev" >&2 ;;
        arch|manjaro) echo "  sudo pacman -S python python-gobject gtk3 python-evdev python-pyudev" >&2 ;;
        opensuse*|opensuse-leap|opensuse-tumbleweed) echo "  sudo zypper install python3 python3-gobject-Gdk python3-gobject-Gtk3 python3-evdev python3-pyudev" >&2 ;;
        *) echo "  $(msg "Install Python 3, PyGObject with GTK 3, evdev and pyudev through your distribution's package manager." "Instale Python 3, PyGObject com GTK 3, evdev e pyudev pelo gerenciador da distribuição.")" >&2 ;;
    esac
    exit 1
fi

install -d -m 0755 "$D$LIB" "$D$BIN" "$D$SHARE" \
    "$D$PREFIX/share/applications" "$D$PREFIX/share/icons/hicolor/scalable/apps" \
    "$D$PREFIX/share/doc" "$D/etc/xdg/autostart"
# Manifesto montado à medida que os arquivos são copiados (caminhos finais, sem DESTDIR).
MANIFEST_TMP="$(mktemp)"
trap 'rm -f "$MANIFEST_TMP"' EXIT HUP INT TERM
record() { printf '%s\n' "$@" >> "$MANIFEST_TMP"; }

MODULES="$(cd "$ROOT/src" && find . -name __pycache__ -prune -o -type f -name '*.py' -print | sed 's|^\./||' | sort)"
while IFS= read -r module; do
    mode=0644
    [ "$(head -c 2 "$ROOT/src/$module")" = '#!' ] && mode=0755
    install -D -m "$mode" "$ROOT/src/$module" "$D$LIB/$module"
    record "$LIB/$module"
done <<EOF
$MODULES
EOF
# A versão com a branch e o commit, fora de uma versão oficial, como no .deb.
BUILD_VERSION="$(/bin/sh "$ROOT/tools/build-version.sh")"
sed -i "s/^APP_VERSION = .*/APP_VERSION = \"$BUILD_VERSION\"/" "$D$LIB/app_info.py"
RESOURCES="$(cd "$ROOT/src" && find resources -type f -print | sort)"
while IFS= read -r resource; do
    install -D -m 0644 "$ROOT/src/$resource" "$D$LIB/$resource"
    record "$LIB/$resource"
done <<EOF
$RESOURCES
EOF
# Traduções (beta.12): cada po/<idioma>.po vira locale/<idioma>/LC_MESSAGES/fastpad.mo, gerado em Python.
[ -f "$ROOT/po/pt_BR.po" ] || { echo "$(msg "ERROR: translation po/pt_BR.po missing." "ERRO: tradução po/pt_BR.po ausente.")" >&2; exit 1; }
LOCALE_TMP="$(mktemp -d)"
trap 'rm -f "$MANIFEST_TMP"; rm -rf "$LOCALE_TMP"' EXIT HUP INT TERM
"$PYTHON" "$ROOT/tools/translations.py" compile "$LOCALE_TMP" >/dev/null
TRANSLATIONS="$(cd "$LOCALE_TMP" && find . -type f -name '*.mo' -print | sed 's|^\./||' | sort)"
while IFS= read -r translation; do
    [ -n "$translation" ] || continue
    install -D -m 0644 "$LOCALE_TMP/$translation" "$D$LIB/locale/$translation"
    record "$LIB/locale/$translation"
done <<EOF
$TRANSLATIONS
EOF
install -m 0644 "$ROOT/README.md" "$D$PREFIX/share/doc/fastpad-README.md"

cat > "$D$BIN/fastpad-monitor" <<EOF
#!/bin/sh
exec "$PYTHON" "$LIB/monitor_main.py" "\$@"
EOF
cat > "$D$BIN/fastpad-config" <<EOF
#!/bin/sh
exec "$PYTHON" "$LIB/config_main.py" "\$@"
EOF
chmod 0755 "$D$BIN/fastpad-monitor" "$D$BIN/fastpad-config"

# Use systemd user service when available; otherwise XDG autostart runs the
# monitor directly. No package-manager files are written into the user HOME.
if [ "$SYSTEMD_AVAILABLE" -eq 1 ]; then
    install -d -m 0755 "$D$PREFIX/lib/systemd/user"
    sed 's|/usr/bin/fastpad-monitor|/usr/local/bin/fastpad-monitor|g' \
        "$ROOT/debian/usr/lib/systemd/user/fastpad.service" \
        > "$D$PREFIX/lib/systemd/user/fastpad.service"
    { printf '#!/bin/sh\nset -eu\n'; printf '%s' "$SNIPPET"; cat <<'EOF'
if [ -z "${XDG_RUNTIME_DIR:-}" ] || [ ! -S "${XDG_RUNTIME_DIR}/bus" ]; then
    echo "FastPad: $(msg "no user bus; autostart will try again at the graphical login." "sem barramento de usuário; o autostart tentará novamente no login gráfico.")"
    exit 0
fi
set --
[ -n "${DISPLAY:-}" ] && set -- "$@" DISPLAY
[ -n "${WAYLAND_DISPLAY:-}" ] && set -- "$@" WAYLAND_DISPLAY
[ -n "${XAUTHORITY:-}" ] && set -- "$@" XAUTHORITY
[ "$#" -eq 0 ] || systemctl --user import-environment "$@" >/dev/null 2>&1 || true
# O serviço que um AppImage criou na pasta do usuário valeria no lugar deste.
/bin/sh /usr/local/lib/fastpad/resources/setup/retire-appimage.sh || true
systemctl --user daemon-reload
systemctl --user reset-failed fastpad.service >/dev/null 2>&1 || true
# Sempre um monitor novo: entre duas sessões o systemd religa o que caiu com a anterior, ainda sem a tela e sem a leitura do
# controle, e ele não tenta de novo.
systemctl --user enable fastpad.service
systemctl --user restart fastpad.service
EOF
    } > "$D$LIB/start-service.sh"
else
    cat > "$D$LIB/start-service.sh" <<'EOF'
#!/bin/sh
# Non-systemd fallback: launch one monitor in this graphical session.
if pgrep -u "$(id -u)" -f '/usr/local/lib/fastpad/monitor_main\.py' >/dev/null 2>&1; then exit 0; fi
nohup /usr/local/bin/fastpad-monitor >/dev/null 2>&1 &
EOF
fi
chmod 0755 "$D$LIB/start-service.sh"

sed 's|/usr/lib/fastpad/start-service.sh|/usr/local/lib/fastpad/start-service.sh|g' \
    "$ROOT/debian/etc/xdg/autostart/fastpad-autostart.desktop" \
    > "$D/etc/xdg/autostart/fastpad-autostart.desktop"
sed 's|Exec=fastpad-monitor|Exec=/usr/local/bin/fastpad-monitor|g; /X-AppInstall-Package=/d' \
    "$ROOT/debian/usr/share/applications/fastpad-config.desktop" \
    > "$D$PREFIX/share/applications/fastpad-config.desktop"
install -m 0644 "$ROOT/debian/usr/share/icons/hicolor/scalable/apps/fastpad.svg" \
    "$D$PREFIX/share/icons/hicolor/scalable/apps/fastpad.svg"

# Installed manual uninstaller and menu entry are also included in the manifest.
install -m 0755 "$ROOT/uninstall.sh" "$D$LIB/uninstall.sh"
cat > "$D$BIN/fastpad-uninstall" <<EOF
#!/bin/sh
exec "$LIB/uninstall.sh" "\$@"
EOF
chmod 0755 "$D$BIN/fastpad-uninstall"
cat > "$D$PREFIX/share/applications/fastpad-uninstall.desktop" <<'EOF'
[Desktop Entry]
Version=1.0
Type=Application
Name=Uninstall FastPad
Name[pt_BR]=Desinstalar FastPad
Comment=Removes FastPad and its services
Comment[pt_BR]=Remove o FastPad e seus serviços
Exec=/usr/local/bin/fastpad-uninstall
Icon=fastpad
Terminal=true
Categories=System;Settings;
EOF

# Manifest is authoritative for manual-mode global file removal.
record \
    "$LIB/start-service.sh" \
    "$LIB/uninstall.sh" \
    "$BIN/fastpad-monitor" \
    "$BIN/fastpad-config" \
    "$BIN/fastpad-uninstall" \
    "$PREFIX/share/applications/fastpad-config.desktop" \
    "$PREFIX/share/doc/fastpad-README.md" \
    "$PREFIX/share/applications/fastpad-uninstall.desktop" \
    "$PREFIX/share/icons/hicolor/scalable/apps/fastpad.svg" \
    /etc/xdg/autostart/fastpad-autostart.desktop
if [ "$SYSTEMD_AVAILABLE" -eq 1 ]; then
    record "$PREFIX/lib/systemd/user/fastpad.service"
fi
# Reinstalação por cima de uma instalação manual anterior: o que o manifesto antigo registrava e o
# novo não registra mais (módulo que saiu de src/, uninstall-manual.sh) é apagado agora; senão
# ficaria fora de qualquer manifesto e a desinstalação não conseguiria limpar a pasta.
if [ -r "$D$MANIFEST" ]; then
    while IFS= read -r old; do
        [ -n "$old" ] || continue
        grep -Fxq -- "$old" "$MANIFEST_TMP" && continue
        case "$old" in
            /usr/local/*|/etc/xdg/autostart/fastpad-autostart.desktop) rm -f -- "$D$old" ;;
        esac
    done < "$D$MANIFEST"
fi
install -m 0644 "$MANIFEST_TMP" "$D$MANIFEST"

if [ -n "$DESTDIR" ]; then
    echo "FastPad: $(msg "files installed in $DESTDIR (service, caches and diagnostic do not run with DESTDIR)." "arquivos instalados em $DESTDIR (serviço, caches e diagnóstico não rodam com DESTDIR).")"
    exit 0
fi

# A tela de login, pronta e desligada (ou como já estava). Sem ela, o resto do programa funciona.
/bin/sh "$LIB/resources/setup/setup.sh" prepare-login >/dev/null 2>&1 || \
    echo "$(msg "WARNING: the login screen could not be prepared." "AVISO: não foi possível preparar a tela de login.")"

if [ "$SYSTEMD_AVAILABLE" -eq 1 ]; then
    systemctl --user daemon-reload >/dev/null 2>&1 || true
    if [ -n "${SUDO_USER:-}" ]; then
        user_home=$(getent passwd "$SUDO_USER" | cut -d: -f6)
        uid=$(id -u "$SUDO_USER")
        runtime="/run/user/$uid"
        if [ -n "$user_home" ] && [ -S "$runtime/bus" ]; then
            runuser -u "$SUDO_USER" -- env HOME="$user_home" USER="$SUDO_USER" LOGNAME="$SUDO_USER" \
                XDG_RUNTIME_DIR="$runtime" DBUS_SESSION_BUS_ADDRESS="unix:path=$runtime/bus" \
                /bin/sh -c '/bin/sh /usr/local/lib/fastpad/resources/setup/retire-appimage.sh; systemctl --user daemon-reload && systemctl --user enable --now fastpad.service' \
                || echo "$(msg "WARNING: the service did not start in this session; autostart will try at the next login." "AVISO: o serviço não iniciou nesta sessão; o autostart tentará no próximo login.")"
        fi
    fi
fi

if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database -q "$PREFIX/share/applications" || true; fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then gtk-update-icon-cache -f -t "$PREFIX/share/icons/hicolor" >/dev/null 2>&1 || true; fi
"$BIN/fastpad-monitor" --check || { echo "$(msg "ERROR: the run diagnostic failed after the manual installation." "ERRO: o diagnóstico de execução falhou após a instalação manual.")" >&2; exit 1; }
echo "$(msg "FastPad installed manually in /usr/local. Remove it with: fastpad-uninstall" "FastPad instalado manualmente em /usr/local. Remova com: fastpad-uninstall")"
