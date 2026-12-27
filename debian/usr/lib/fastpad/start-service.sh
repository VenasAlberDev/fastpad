#!/bin/sh
set -eu
UNIT=fastpad.service
# Idioma das mensagens, o mesmo que o programa usa: o primeiro definido de LANGUAGE, LC_ALL,
# LC_MESSAGES e LANG. Português quando começa por "pt"; inglês em qualquer outro caso.
case "${LANGUAGE:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pt*) GL_PT=1 ;; *) GL_PT=0 ;; esac
# msg INGLÊS PORTUGUÊS: o texto no idioma do sistema.
msg() { if [ "$GL_PT" -eq 1 ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }

if ! MANAGER_ENV="$(/usr/bin/systemctl --user show-environment 2>&1)"; then
    echo "FastPad: $(msg "ERROR: could not reach the user's systemd. Check XDG_RUNTIME_DIR and DBUS_SESSION_BUS_ADDRESS." "ERRO: não foi possível acessar o systemd do usuário. Verifique XDG_RUNTIME_DIR e DBUS_SESSION_BUS_ADDRESS.")" >&2
    echo "$(msg Detail: Detalhe:) $MANAGER_ENV" >&2
    exit 1
fi

# Installed after an AppImage: its unit and autostart, in the user's folder, would take the place of the package's.
# The AppImage carries a copy of this script, which must not do it.
case "$0" in
    /usr/lib/fastpad/*) /bin/sh /usr/lib/fastpad/resources/setup/retire-appimage.sh || true ;;
esac

# Import only graphical variables actually present in this process. During
# postinst, the graphical variables may be absent; in that case preserve the
# environment already stored by the user's systemd manager.
set --
[ -n "${DISPLAY:-}" ] && set -- "$@" DISPLAY
[ -n "${WAYLAND_DISPLAY:-}" ] && set -- "$@" WAYLAND_DISPLAY
[ -n "${XAUTHORITY:-}" ] && set -- "$@" XAUTHORITY
[ -n "${XDG_SESSION_TYPE:-}" ] && set -- "$@" XDG_SESSION_TYPE
[ -n "${XDG_CURRENT_DESKTOP:-}" ] && set -- "$@" XDG_CURRENT_DESKTOP
if [ "$#" -gt 0 ]; then
    /usr/bin/systemctl --user import-environment "$@" || {
        echo "FastPad: $(msg "WARNING: could not import every graphical variable into the user's systemd." "AVISO: não foi possível importar todas as variáveis gráficas para o systemd do usuário.")" >&2
    }
fi

MANAGER_ENV="$(/usr/bin/systemctl --user show-environment 2>/dev/null || true)"
if ! printf '%s\n' "$MANAGER_ENV" | grep -Eq '^(DISPLAY|WAYLAND_DISPLAY)=.'; then
    echo "FastPad: $(msg "graphical session not detected. Autostart will start the service at the next graphical login." "sessão gráfica não detectada. O serviço será iniciado pelo autostart no próximo login gráfico.")"
    exit 0
fi

/usr/bin/systemctl --user daemon-reload
/usr/bin/systemctl --user reset-failed "$UNIT" >/dev/null 2>&1 || true
# Sempre um monitor novo: entre duas sessões o systemd religa o que caiu com a anterior, ainda sem a tela e sem a leitura do
# controle, e ele não tenta de novo.
if ! { /usr/bin/systemctl --user enable "$UNIT" && /usr/bin/systemctl --user restart "$UNIT"; }; then
    echo "FastPad: $(msg "ERROR: systemd could not enable/start $UNIT." "ERRO: o systemd não conseguiu habilitar/iniciar $UNIT.")" >&2
    /usr/bin/systemctl --user status "$UNIT" --no-pager -l >&2 || true
    /usr/bin/journalctl --user -u "$UNIT" -n 40 --no-pager -o cat >&2 || true
    /usr/bin/systemctl --user stop "$UNIT" >/dev/null 2>&1 || true
    exit 1
fi

sleep 1
ACTIVE_STATE=$(/usr/bin/systemctl --user show -p ActiveState --value "$UNIT" 2>/dev/null || true)
SUB_STATE=$(/usr/bin/systemctl --user show -p SubState --value "$UNIT" 2>/dev/null || true)
if [ "$ACTIVE_STATE" != active ] || [ "$SUB_STATE" != running ]; then
    echo "FastPad: $(msg "ERROR: the service did not stay running (ActiveState=$ACTIVE_STATE, SubState=$SUB_STATE)." "ERRO: o serviço não permaneceu em execução (ActiveState=$ACTIVE_STATE, SubState=$SUB_STATE).")" >&2
    echo "$(msg Check: Verifique:) journalctl --user -u $UNIT -b -n 100 --no-pager -o cat" >&2
    /usr/bin/systemctl --user status "$UNIT" --no-pager -l >&2 || true
    /usr/bin/journalctl --user -u "$UNIT" -n 40 --no-pager -o cat >&2 || true
    /usr/bin/systemctl --user stop "$UNIT" >/dev/null 2>&1 || true
    exit 1
fi

echo "FastPad: $(msg "service enabled and active in the current session." "serviço habilitado e ativo na sessão atual.")"
