#!/bin/sh
# Package-owned lifecycle helper. All installed program files are managed by dpkg.
# This helper only starts or stops the per-user service and the app processes. It never removes
# user files: ~/.config/fastpad and ~/.local/state/fastpad are preserved on
# upgrade and on remove.
set -u

ACTION="${1:-start}"
APP_UNIT="fastpad.service"
# Idioma das mensagens, o mesmo que o programa usa: o primeiro definido de LANGUAGE, LC_ALL,
# LC_MESSAGES e LANG. Português quando começa por "pt"; inglês em qualquer outro caso.
case "${LANGUAGE:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pt*) GL_PT=1 ;; *) GL_PT=0 ;; esac
# msg INGLÊS PORTUGUÊS: o texto no idioma do sistema.
msg() { if [ "$GL_PT" -eq 1 ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }

log() { printf '%s\n' "FastPad: $*"; }

userctl() {
    user="$1"; home="$2"; uid="$3"; shift 3
    runtime="/run/user/$uid"
    bus="$runtime/bus"
    [ -S "$bus" ] || return 1
    command -v runuser >/dev/null 2>&1 || return 1
    runuser -u "$user" -- env \
        HOME="$home" USER="$user" LOGNAME="$user" \
        XDG_RUNTIME_DIR="$runtime" DBUS_SESSION_BUS_ADDRESS="unix:path=$bus" \
        /usr/bin/systemctl --user "$@"
}

# Só os programas do FastPad: os do pacote de antes da 1.0.0, com outro nome, são parados pelo próprio pacote quando o APT o tira.
process_matches_app() {
    pid="$1"
    cmd=$(ps -p "$pid" -o args= 2>/dev/null || true)
    case "$cmd" in
        *"/usr/lib/fastpad/monitor_main.py"*|\
        *"/usr/lib/fastpad/lock_main.py"*|\
        *"/usr/lib/fastpad/config_main.py"*) return 0 ;;
    esac
    return 1
}

app_pids() {
    uid="$1"
    command -v pgrep >/dev/null 2>&1 || return 0
    for pid in $(pgrep -u "$uid" -f '(monitor_main|config_main|lock_main)\.py' 2>/dev/null || true); do
        if process_matches_app "$pid"; then
            printf '%s\n' "$pid"
        fi
    done
}

terminate_app_processes() {
    uid="$1"
    pids=$(app_pids "$uid")
    [ -n "$pids" ] || return 0
    for pid in $pids; do kill -TERM "$pid" 2>/dev/null || true; done
    sleep 1
    for pid in $(app_pids "$uid"); do kill -KILL "$pid" 2>/dev/null || true; done
}

stop_generated_autostart_units() {
    user="$1"; home="$2"; uid="$3"
    units=$(userctl "$user" "$home" "$uid" list-units --all --plain --no-legend 2>/dev/null \
        | awk '$1 ~ /^app-fastpad.*autostart/ {print $1}' || true)
    for unit in $units; do
        userctl "$user" "$home" "$uid" stop "$unit" >/dev/null 2>&1 || true
    done
}

stop_user_for_upgrade() {
    user="$1"; uid="$2"; home="$3"
    userctl "$user" "$home" "$uid" stop "$APP_UNIT" >/dev/null 2>&1 || true
    stop_generated_autostart_units "$user" "$home" "$uid"
    terminate_app_processes "$uid"
}

stop_user_for_remove() {
    user="$1"; uid="$2"; home="$3"
    userctl "$user" "$home" "$uid" disable --now "$APP_UNIT" >/dev/null 2>&1 || true
    stop_generated_autostart_units "$user" "$home" "$uid"
    terminate_app_processes "$uid"
    userctl "$user" "$home" "$uid" daemon-reload >/dev/null 2>&1 || true
}

verify_user_stopped() {
    user="$1"; uid="$2"
    failed=0
    for pid in $(app_pids "$uid"); do
        log "$(msg "WARNING: FastPad process $pid is still running for $user." "AVISO: processo $pid do FastPad ainda está ativo para $user.")"
        failed=1
    done
    [ "$failed" -eq 0 ]
}

list_local_users() {
    getent passwd | awk -F: '$3 >= 1000 && $3 < 60000 && $6 ~ /^\// {print $1 ":" $3 ":" $6}'
}

# The loops read the user list from a here-document, not from a pipe: in "cmd | while" the loop
# runs in a subshell and an "exit 1" inside it would not stop the package operation.
USERS=$(list_local_users)

case "$ACTION" in
    start)
        found_session=0
        for bus in /run/user/[0-9]*/bus; do
            [ -S "$bus" ] || continue
            runtime=${bus%/bus}
            uid=${runtime##*/}
            entry=$(getent passwd "$uid" 2>/dev/null || true)
            [ -n "$entry" ] || continue
            user=$(printf '%s' "$entry" | cut -d: -f1)
            home=$(printf '%s' "$entry" | cut -d: -f6)
            [ -n "$user" ] && [ -n "$home" ] || continue
            case "$uid" in *[!0-9]*|'') continue ;; esac
            [ "$uid" -ge 1000 ] 2>/dev/null || continue
            [ "$uid" -lt 60000 ] 2>/dev/null || continue

            found_session=1
            log "$(msg "checking dependencies and starting the service in the session of $user." "verificando dependências e iniciando o serviço na sessão de $user.")"
            if ! runuser -u "$user" -- env \
                HOME="$home" USER="$user" LOGNAME="$user" \
                XDG_RUNTIME_DIR="$runtime" DBUS_SESSION_BUS_ADDRESS="unix:path=$bus" \
                /usr/lib/fastpad/start-service.sh; then
                log "$(msg "ERROR: could not start the service in the session of $user." "ERRO: não foi possível iniciar o serviço na sessão de $user.")"
                exit 1
            fi
        done
        if [ "$found_session" -eq 0 ]; then
            log "$(msg "no active graphical session found; autostart will start the service at the next login." "nenhuma sessão gráfica ativa encontrada; o autostart iniciará o serviço no próximo login.")"
        fi
        ;;
    upgrade)
        while IFS=: read -r user uid home; do
            [ -n "$user" ] || continue
            stop_user_for_upgrade "$user" "$uid" "$home"
        done <<EOF
$USERS
EOF
        ;;
    remove)
        while IFS=: read -r user uid home; do
            [ -n "$user" ] || continue
            stop_user_for_remove "$user" "$uid" "$home"
        done <<EOF
$USERS
EOF
        while IFS=: read -r user uid home; do
            [ -n "$user" ] || continue
            if ! verify_user_stopped "$user" "$uid"; then
                log "$(msg "ERROR: FastPad is still running in the account $user. The removal was stopped." "ERRO: o FastPad ainda está em execução na conta $user. A remoção foi interrompida.")"
                exit 1
            fi
        done <<EOF
$USERS
EOF
        ;;
    *)
        echo "$(msg Usage: Uso:) $0 {start|upgrade|remove}" >&2
        exit 2
        ;;
esac
exit 0
