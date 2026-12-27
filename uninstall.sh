#!/bin/sh
# Único desinstalador do FastPad.
# - Pacote Debian: apt-get remove (o hook do pacote para o serviço e os processos).
# - Instalação manual em /usr/local: remove os arquivos do manifesto. Esta cópia também é
#   instalada em /usr/local/lib/fastpad/uninstall.sh (atalho fastpad-uninstall).
# Nunca apaga os dados do usuário: ~/.config/fastpad e ~/.local/state/fastpad
# ficam onde estão. Para apagá-los, remova as pastas à mão.
# DESTDIR (só para testes): a instalação manual procurada e removida fica sob esse diretório.
set -eu
SELF="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)/$(basename -- "$0")"
D="${DESTDIR:-}"
MANIFEST=/usr/local/share/fastpad/install-manifest.txt
# Idioma das mensagens, o mesmo que o programa usa: o primeiro definido de LANGUAGE, LC_ALL,
# LC_MESSAGES e LANG. Português quando começa por "pt"; inglês em qualquer outro caso.
case "${LANGUAGE:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pt*) GL_PT=1 ;; *) GL_PT=0 ;; esac
# msg INGLÊS PORTUGUÊS: o texto no idioma do sistema.
msg() { if [ "$GL_PT" -eq 1 ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }

log() { echo "FastPad: $*"; }

remove_manual_installation() {
    # Roda como root (ou com DESTDIR, em teste). Para o serviço e os processos de cada usuário,
    # depois apaga só o que o manifesto registra.
    systemd_available=0
    if command -v systemctl >/dev/null 2>&1 && [ -d /run/systemd/system ]; then
        systemd_available=1
    fi
    users=$(getent passwd 2>/dev/null | awk -F: '$3 >= 1000 && $3 < 60000 && $6 ~ /^\// {print $1 ":" $3 ":" $6}' || true)
    while IFS=: read -r user uid home; do
        [ -n "$user" ] || continue
        runtime="/run/user/$uid"
        bus="$runtime/bus"
        if [ "$systemd_available" -eq 1 ] && [ -S "$bus" ] && command -v runuser >/dev/null 2>&1; then
            runuser -u "$user" -- env HOME="$home" USER="$user" LOGNAME="$user" \
                XDG_RUNTIME_DIR="$runtime" DBUS_SESSION_BUS_ADDRESS="unix:path=$bus" \
                systemctl --user disable --now fastpad.service >/dev/null 2>&1 || true
        fi
        pids=$(pgrep -u "$uid" -f '/usr/local/lib/fastpad/(monitor|config|lock)_main\.py' 2>/dev/null || true)
        for pid in $pids; do kill -TERM "$pid" 2>/dev/null || true; done
        [ -z "$pids" ] || sleep 1
        for pid in $pids; do kill -KILL "$pid" 2>/dev/null || true; done
    done <<EOF
$users
EOF
    if [ "$systemd_available" -eq 1 ] && [ -z "$D" ]; then
        if [ -f /etc/systemd/system/fastpad-bt-ssp.service ] && [ -x /usr/local/lib/fastpad/devices/bluetooth/ssp_helper.py ]; then
            /usr/local/lib/fastpad/devices/bluetooth/ssp_helper.py disable >/dev/null 2>&1 || true
        fi
        # O que ficou fora do manifesto: a regra do teclado, a cópia do serviço Bluetooth e a tela de login.
        if [ -r /usr/local/lib/fastpad/resources/setup/setup.sh ]; then
            /bin/sh /usr/local/lib/fastpad/resources/setup/setup.sh undo global-shortcut bluetooth-fix login-screen >/dev/null 2>&1 || true
        fi
        systemctl --global disable fastpad.service >/dev/null 2>&1 || true
        systemctl daemon-reload >/dev/null 2>&1 || true
    fi

    # Arquivos do manifesto em ordem reversa; os ausentes são ignorados (pode rodar de novo).
    entries=$(tac "$D$MANIFEST")
    while IFS= read -r path; do
        case "$path" in
            /usr/local/*|/etc/xdg/autostart/fastpad-autostart.desktop) rm -f -- "$D$path" ;;
        esac
    done <<EOF
$entries
EOF
    rm -f -- "$D$MANIFEST"
    # Pasta do app: só o bytecode que o Python gravou (o --check da instalação roda como root) e as
    # pastas que ficaram vazias. Qualquer outro arquivo fica e aparece no aviso do fim.
    if [ -d "$D/usr/local/lib/fastpad" ]; then
        find "$D/usr/local/lib/fastpad" -path '*/__pycache__/*.pyc' -type f -delete
        find "$D/usr/local/lib/fastpad" -depth -type d -empty -delete
    fi
    for dir in \
        /usr/local/share/applications \
        /usr/local/share/doc \
        /usr/local/share/fastpad \
        /usr/local/share/icons/hicolor/scalable/apps \
        /usr/local/share/icons/hicolor/scalable \
        /usr/local/share/icons/hicolor \
        /usr/local/share/icons \
        /usr/local/share \
        /usr/local/lib/systemd/user \
        /usr/local/lib/systemd \
        /usr/local/bin; do
        rmdir "$D$dir" 2>/dev/null || true
    done
    if [ -z "$D" ]; then
        if command -v update-desktop-database >/dev/null 2>&1; then update-desktop-database -q /usr/local/share/applications >/dev/null 2>&1 || true; fi
        if command -v gtk-update-icon-cache >/dev/null 2>&1; then gtk-update-icon-cache -f -t /usr/local/share/icons/hicolor >/dev/null 2>&1 || true; fi
    fi

    for path in /usr/local/lib/fastpad /usr/local/share/fastpad \
        /usr/local/bin/fastpad-monitor /usr/local/bin/fastpad-config \
        /usr/local/share/applications/fastpad-config.desktop \
        /usr/local/lib/systemd/user/fastpad.service \
        /etc/xdg/autostart/fastpad-autostart.desktop; do
        if [ -e "$D$path" ]; then
            log "$(msg "WARNING: $path still exists; check it by hand." "AVISO: ainda existe $path; revise manualmente.")"
            exit 1
        fi
    done
    log "$(msg "manual installation removed and verified; your data in ~/.config/fastpad was kept." "instalação manual removida e verificada; seus dados em ~/.config/fastpad foram mantidos.")"
}

if [ "${1:-}" = --manual-root ]; then
    [ "$(id -u)" -eq 0 ] || [ -n "$D" ] || { echo "$(msg "Internal use: run uninstall.sh without arguments." "Uso interno: execute uninstall.sh sem argumentos.")" >&2; exit 1; }
    remove_manual_installation
    exit 0
fi

[ "$(id -u)" -ne 0 ] || { echo "$(msg "Run as a normal user; the uninstaller will ask for privileges." "Execute como usuário normal; o desinstalador solicitará privilégios.")" >&2; exit 1; }

STATUS=""
if command -v dpkg-query >/dev/null 2>&1; then
    STATUS="$(dpkg-query -W -f='${db:Status-Status}' fastpad 2>/dev/null || true)"
fi

if [ "$STATUS" = installed ] && command -v apt-get >/dev/null 2>&1; then
    log "$(msg "removing the package through APT/DPKG (your data is kept)." "removendo o pacote pelo APT/DPKG (seus dados são mantidos).")"
    sudo apt-get remove fastpad
    STATUS_AFTER="$(dpkg-query -W -f='${db:Status-Status}' fastpad 2>/dev/null || true)"
    case "$STATUS_AFTER" in
        installed|unpacked|half-configured|half-installed)
            echo "$(msg "ERROR: DPKG still lists the package as $STATUS_AFTER." "ERRO: DPKG ainda registra o pacote como $STATUS_AFTER.")" >&2; exit 1 ;;
    esac
elif [ -r "$D$MANIFEST" ]; then
    log "$(msg "removing the tracked manual installation in /usr/local (your data is kept)." "removendo a instalação manual rastreada em /usr/local (seus dados são mantidos).")"
    sudo /bin/sh "$SELF" --manual-root
else
    log "$(msg "no installation found." "nenhuma instalação encontrada.")"
fi

echo "$(msg "Final check:" "Verificação final:")"
if command -v dpkg-query >/dev/null 2>&1; then
    dpkg-query -W fastpad 2>&1 || true
fi
pgrep -af 'fastpad' || true
