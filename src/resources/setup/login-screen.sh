# shellcheck shell=sh
# Sem "#!": roda pelo /bin/sh, como o setup.sh ao lado; quem o chama é o /opt/fastpad-login/start.
# É o programa que o LightDM executa (/usr/share/xgreeters/fastpad-login.desktop).
#   login-screen.sh          abre a tela de login do FastPad
#   login-screen.sh button   abre a original do sistema; a do FastPad entra no lugar quando apertam um botão do controle, e
#                            um botão dela traz a original de volta
# Se a do FastPad não abrir, travar antes de aparecer ou cair, fica (ou volta) a original.
HERE=$(dirname "$0")
MODE=${1:-always}
ORIGINAL=${FASTPAD_ORIGINAL_GREETER:-slick-greeter}
LIMIT=${FASTPAD_LOGIN_LIMIT:-15}
BACK=10         # o código de saída de quem pediu a original de volta (login_main.py)

NAME=$(mktemp -u "${XDG_RUNTIME_DIR:-/tmp}/fastpad-login-XXXXXX")
READY=$NAME.ready           # a do FastPad apareceu
TAKEN=$NAME.taken           # ela vai fechar a original: daqui em diante, o prazo para aparecer conta
SYSTEM='' SCREEN='' GUARD=''
AGAIN=''        # --back: a original está voltando, e a nossa imagem se apaga sobre ela

stop() {
    # shellcheck disable=SC2086  (os que não foram abertos somem da lista)
    kill $SYSTEM $SCREEN $GUARD 2>/dev/null
    rm -f "$READY" "$TAKEN"
}

guard() {
    while [ ! -e "$READY" ]; do
        if [ "$MODE" != button ] || [ -e "$TAKEN" ]; then
            [ "$LIMIT" -gt 0 ] || { kill -KILL "$SCREEN" 2>/dev/null; break; }
            LIMIT=$((LIMIT - 1))
        fi
        sleep 1
    done
}

trap 'stop; exit 0' TERM INT HUP
while :; do
    if [ "$MODE" = button ]; then
        "$ORIGINAL" &
        SYSTEM=$!
        # shellcheck disable=SC2086  (vazio, some)
        python3 "$HERE/../../login_main.py" --ready "$READY" --over "$SYSTEM" --taken "$TAKEN" $AGAIN &
    else
        python3 "$HERE/../../login_main.py" --ready "$READY" &
    fi
    SCREEN=$!
    guard &
    GUARD=$!
    if [ "$MODE" = button ]; then
        wait "$SYSTEM"
        STATUS=$?
        SYSTEM=''
        [ -e "$TAKEN" ] || { stop; exit "$STATUS"; }        # entraram pela original, ou ela caiu: o LightDM decide, como sem nós
    fi
    wait "$SCREEN"
    STATUS=$?
    stop
    SCREEN='' GUARD=''
    [ "$STATUS" -eq "$BACK" ] || break
    AGAIN=--back
done
[ "$STATUS" -eq 0 ] && exit 0
echo "fastpad-login: failed ($STATUS); opening $ORIGINAL" >&2
trap - TERM INT HUP
exec "$ORIGINAL"
