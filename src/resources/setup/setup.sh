# shellcheck shell=sh
# Sem "#!": quem o roda é o /bin/sh, e como recurso ele é instalado sem permissão de execução.
# O que "Preparar o sistema" faz como root; quem chama é system/system_setup.py, que manda esta pasta pela entrada padrão:
# o root não lê o AppImage montado pelo usuário.
#   setup.sh install GERENCIADOR ITEM[:PACOTE,PACOTE]...
#       ITEM: bluetooth, virtual-keyboard, global-shortcut, bluetooth-fix, login-screen (sempre a do FastPad),
#       login-screen=button (só quando apertam um botão do controle) ou login-screen=off (a do sistema); GERENCIADOR: apt,
#       dnf, pacman, zypper ou none
#   setup.sh undo [ITEM...]   remove a regra do teclado e o serviço Bluetooth, ou só os itens dados (também login-screen); os
#       programas instalados ficam
#   setup.sh prepare-login    ao instalar o FastPad: a tela de login pronta, e desligada até alguém a escolher
# Um item que falha não impede os outros. Cada um termina com uma linha "FASTPAD-RESULT ok|failed ITEM".
# "FASTPAD-WARNING keyboard|adapter|login": o item deu certo, mas só vale por inteiro depois de reiniciar o computador.
# DESTDIR (só para testes; o pkexec e o sudo não o repassam): a raiz do sistema.
set -u
HERE="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)"
D="${DESTDIR:-}"
[ -n "$D" ] || PATH=/usr/sbin:/usr/bin:/sbin:/bin       # o Python e o systemctl do sistema, não os de /usr/local
export PATH LC_ALL=C.UTF-8
umask 022
RULE="$D/etc/udev/rules.d/70-fastpad-setup-keyboard.rules"
FIX="$D/opt/fastpad-bluetooth"
HELPER="$FIX/devices/bluetooth/ssp_helper.py"
UNIT="$D/etc/systemd/system/fastpad-bt-ssp.service"
LOGIN="$D/opt/fastpad-login"
LOGIN_CONF="$D/etc/lightdm/lightdm.conf.d/95-fastpad.conf"
LOGIN_ENTRY="$D/usr/share/xgreeters/fastpad-login.desktop"
LOGIN_FILES="$D/var/lib/fastpad-login"
STATUS=0

install_packages() {
    case "$MANAGER" in
        apt)
            export DEBIAN_FRONTEND=noninteractive
            # A lista de pacotes pode estar vazia ou velha: só então ela é atualizada.
            apt-get -o DPkg::Lock::Timeout=120 install -y "$@" || {
                apt-get -o DPkg::Lock::Timeout=120 update && apt-get -o DPkg::Lock::Timeout=120 install -y "$@"; } ;;
        dnf) dnf install -y "$@" ;;
        # Sem -y: atualizar só a lista, sem o sistema, é o que o Arch pede para não fazer.
        pacman) pacman -S --needed --noconfirm "$@" ;;
        zypper) zypper --non-interactive install "$@" ;;
        *) echo "no package manager for: $*"; return 1 ;;
    esac
}

has_systemd() { [ -n "$D" ] || [ -d /run/systemd/system ]; }

start_bluetooth() {
    ! has_systemd || systemctl enable --now bluetooth.service      # no Arch, o pacote não liga o serviço
}

# Sem o udevd respondendo, a regra já escrita (ou retirada) vale na próxima partida: não é falha do item.
reload_udev() {
    udevadm control --reload-rules && udevadm trigger --subsystem-match=input --action=change && \
        udevadm settle --timeout=10 || {
            echo "udev did not answer; the keyboard permission changes after a restart"; echo "FASTPAD-WARNING keyboard"; }
}

install_rule() {
    mkdir -p "$(dirname "$RULE")" && cp "$HERE/keyboard.rules" "$RULE" && chmod 0644 "$RULE" && reload_udev
}

# A cópia é do root, fora do AppImage: o serviço roda como root, e nada que o usuário possa mudar pode entrar nele.
install_fix() {
    has_systemd || { echo "systemd is not running"; return 1; }
    rm -rf "$FIX.new"
    mkdir -p "$FIX.new" && cp -R "$HERE/fix/." "$FIX.new/" && chmod -R u=rwX,go=rX "$FIX.new" && \
        chmod 0755 "$FIX.new/devices/bluetooth/ssp_helper.py" || return 1
    [ -n "$D" ] || chown -R 0:0 "$FIX.new" || return 1
    rm -rf "$FIX" && mv "$FIX.new" "$FIX" || return 1
    ! command -v restorecon >/dev/null 2>&1 || restorecon -R "$FIX" || true
    python3 "$HELPER" enable && systemctl try-restart fastpad-bt-ssp.service      # já rodando, ficaria com o código antigo
}

# A pasta do programa instalado no sistema, que só o root muda; a tela de login não roda de um AppImage nem do código-fonte.
installed_folder() {
    for folder in /usr/lib/fastpad /usr/local/lib/fastpad; do
        [ ! -e "$D$folder/login_main.py" ] || { printf '%s' "$folder"; return 0; }
    done
    return 1
}

login_entry() {
    mkdir -p "$(dirname "$LOGIN_ENTRY")" && \
        printf '[Desktop Entry]\nName=FastPad\nExec=%s\nType=Application\n' "$1" > "$LOGIN_ENTRY.new" && \
        chmod 0644 "$LOGIN_ENTRY.new" && mv "$LOGIN_ENTRY.new" "$LOGIN_ENTRY"
}

login_mode() {
    [ -e "$LOGIN_CONF" ] && [ -r "$LOGIN/start" ] || { echo off; return; }
    mode="$(sed -n 's/^MODE=//p' "$LOGIN/start")"
    echo "${mode:-always}"
}

# A tela que o LightDM abre sem nós: a última citada, na ordem em que ele lê as configurações.
system_greeter() {
    for each in "$D"/usr/share/lightdm/lightdm.conf.d/*.conf "$D"/etc/xdg/lightdm/lightdm.conf.d/*.conf \
        "$D"/etc/lightdm/lightdm.conf.d/*.conf "$D/etc/lightdm/lightdm.conf"; do
        [ "$each" = "$LOGIN_CONF" ] || [ ! -r "$each" ] || sed -n 's/^[[:space:]]*greeter-session[[:space:]]*=[[:space:]]*//p' "$each"
    done | sed 's/[[:space:]]*$//' | tail -n 1
}

has_login_library() {
    for each in "$D"/usr/lib/girepository-1.0/LightDM-1.typelib "$D"/usr/lib/*/girepository-1.0/LightDM-1.typelib; do
        [ ! -e "$each" ] || return 0
    done
    return 1
}

# "$1": "always" (a do FastPad), "button" (a original, e a do FastPad quando apertam um botão do controle) ou "off" (a original).
# Quem o LightDM abre é um arquivo daqui, e não o do programa: sem o FastPad (removido, ou no meio de uma atualização), a
# original abre. A configuração vem por último: até ela, nada mudou. Trocar o modo vale na próxima tela de login; só a
# configuração nova espera o LightDM reiniciar.
install_login() {
    # Desligada, a nossa abre o slick-greeter: a quem usa outra tela, isso a trocaria.
    [ "$1" != off ] || [ "$(system_greeter)" = slick-greeter ] || { undo_login; return; }
    program="$(installed_folder)" || { echo "FastPad is not installed on this system"; return 1; }
    [ -e "$D/usr/share/xgreeters/slick-greeter.desktop" ] || { echo "slick-greeter, the original login screen, was not found"; return 1; }
    mkdir -p "$LOGIN" "$(dirname "$LOGIN_CONF")" && chmod 0755 "$LOGIN" || return 1
    cat > "$LOGIN/start.new" <<EOF || return 1
#!/bin/sh
# Criado pelo FastPad; o modo se escolhe nas configurações dele. Desligada, ou sem o programa, abre a tela de login original.
SCREEN=$program/resources/setup/login-screen.sh
MODE=$1
[ "\$MODE" = off ] || [ ! -r "\$SCREEN" ] || exec /bin/sh "\$SCREEN" "\$MODE"
exec slick-greeter
EOF
    chmod 0755 "$LOGIN/start.new" && mv "$LOGIN/start.new" "$LOGIN/start" || return 1
    if [ "$1" = off ]; then
        rm -rf "$LOGIN_FILES"           # sem uso, o fundo e a foto de cada um não ficam à vista dos outros
    else
        login_folders || return 1
    fi
    login_entry /opt/fastpad-login/start || return 1
    [ -e "$LOGIN_CONF" ] || {
        printf '[Seat:*]\ngreeter-session=fastpad-login\n' > "$LOGIN_CONF.new" && \
            chmod 0644 "$LOGIN_CONF.new" && mv "$LOGIN_CONF.new" "$LOGIN_CONF" || return 1; }
    # O LightDM grava o arquivo do processo ao iniciar: mais velho que a configuração, ele ainda não a leu.
    [ "$1" = off ] || [ "$D/run/lightdm.pid" -nt "$LOGIN_CONF" ] || echo "FASTPAD-WARNING login"
}

# Uma pasta de cada pessoa, para o fundo e a foto: a tela de login não lê as pastas pessoais.
login_folders() {
    mkdir -p "$LOGIN_FILES" && chmod 0755 "$LOGIN_FILES" || return 1
    getent passwd | awk -F: '$3 >= 1000 && $3 < 60000 && $1 ~ /^[A-Za-z0-9_][A-Za-z0-9._-]*$/ {print $1, $3, $4}' |
        while read -r name uid gid; do
            mkdir -p "$LOGIN_FILES/$name" && chmod 0755 "$LOGIN_FILES/$name"
            [ -n "$D" ] || chown "$uid:$gid" "$LOGIN_FILES/$name"
        done
}

# Quem instala ou atualiza o FastPad chama: deixa a tela de login pronta e desligada, ou no modo em que já estava. Onde ela não
# serve, nada.
prepare_login() {
    manager="$(readlink "$D/etc/systemd/system/display-manager.service")" || return 0
    [ "${manager##*/}" = lightdm.service ] && [ -e "$D/usr/share/xgreeters/slick-greeter.desktop" ] || return 0
    install_login "$(login_mode)"
}

# O LightDM só lê a configuração ao iniciar. Até lá ele ainda pede a tela "fastpad-login": sem o arquivo dela, ele cai, e as
# sessões abertas caem junto (visto na máquina virtual). Por isso o arquivo fica, e abre a original.
undo_login() {
    [ -e "$LOGIN_CONF" ] || [ -e "$LOGIN" ] || return 0
    rm -f "$LOGIN_CONF" && login_entry slick-greeter && rm -rf "$LOGIN" "$LOGIN_FILES" && echo "FASTPAD-WARNING login"
}

undo_rule() {
    [ -e "$RULE" ] || return 0
    rm -f "$RULE" || return 1
    # A permissão já dada fica no dispositivo: sem retirá-la, valeria até reiniciar. O "change" devolve a de outras regras.
    if command -v setfacl >/dev/null 2>&1; then
        for node in "$D"/dev/input/event*; do
            [ -e "$node" ] || continue
            ! udevadm info -q property -n "$node" 2>/dev/null | grep -qx ID_INPUT_KEYBOARD=1 || setfacl -b "$node" || true
        done
    fi
    reload_udev
}

undo_fix() {
    # O serviço ligado pelo pacote Debian aponta para a pasta dele, e não é daqui.
    if [ -f "$UNIT" ] && grep -Fq /opt/fastpad-bluetooth/ "$UNIT"; then
        python3 "$HELPER" disable
        code=$?
        [ "$code" -ne 3 ] || {
            echo "the Bluetooth adapter did not go back to the default; restart the computer"; echo "FASTPAD-WARNING adapter"; }
        [ "$code" -eq 0 ] || [ "$code" -eq 3 ] || return 1
    fi
    rm -rf "$FIX"
}

# report ITEM COMANDO...: roda o passo e anota o resultado.
report() {
    item="$1"; shift
    if "$@" </dev/null; then echo "FASTPAD-RESULT ok $item"; else echo "FASTPAD-RESULT failed $item"; STATUS=1; fi
}

install_item() {
    packages="${1#*:}"
    case "$1" in
        login-screen*:?*)
            set -- "${1%%:*}"
            # A do sistema não usa o pacote; a instalação manual prepara a nossa sem ele.
            [ "$1" = login-screen=off ] || has_login_library || install_packages "$packages" || return 1 ;;
        *:?*) # shellcheck disable=SC2046  (um argumento por pacote)
            install_packages $(printf '%s' "$packages" | tr , ' ') || return 1 ;;
    esac
    case "${1%%:*}" in
        bluetooth) start_bluetooth ;;
        virtual-keyboard) ;;
        global-shortcut) install_rule ;;
        bluetooth-fix) start_bluetooth && install_fix ;;
        login-screen) install_login always ;;
        login-screen=button|login-screen=off) install_login "${1#*=}" ;;
        *) echo "unknown item: $1"; return 1 ;;
    esac
}

case "${1:-}" in
    install)
        MANAGER="${2:-none}"
        shift 2
        for each in "$@"; do
            name="${each%%:*}"
            report "${name%%=*}" install_item "$each"
        done ;;
    undo)
        shift
        [ "$#" -gt 0 ] || set -- global-shortcut bluetooth-fix
        for each in "$@"; do
            case "$each" in
                global-shortcut) report "$each" undo_rule ;;
                bluetooth-fix) report "$each" undo_fix ;;
                login-screen) report "$each" undo_login ;;
                *) echo "nothing to undo: $each" ;;
            esac
        done ;;
    prepare-login) prepare_login || STATUS=1 ;;
    *) echo "usage: setup.sh install MANAGER ITEM[:PACKAGE,...]... | undo [ITEM]... | prepare-login" >&2; exit 2 ;;
esac
exit "$STATUS"
