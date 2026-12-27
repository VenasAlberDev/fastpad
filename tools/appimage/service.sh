#!/bin/sh
# O serviço do monitor quando o FastPad é um AppImage: unidade e autostart na pasta do usuário, sem root.
#   ensure            cria ou atualiza (arquivo movido, versão nova); não faz nada se o usuário retirou o serviço. Com o
#                     FastPad instalado no sistema, retira o que criou antes, e o serviço instalado assume
#   install-service   o mesmo, a pedido: volta a criar o que foi retirado
#   remove-service    para o serviço e apaga os dois arquivos; as configurações ficam
#   start-service     o que o autostart chama no login
# FASTPAD_SYSTEM_ROOT (só para testes): onde procurar a versão instalada.
set -eu
LIB="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)"
UNIT="${HOME:?}/.config/systemd/user/fastpad.service"
AUTOSTART="${HOME:?}/.config/autostart/fastpad-autostart.desktop"
REMOVED="${HOME:?}/.local/state/fastpad/appimage-service-removed"
MARK="# FastPad AppImage"
# Idioma das mensagens, o mesmo que o programa usa: o primeiro definido de LANGUAGE, LC_ALL,
# LC_MESSAGES e LANG. Português quando começa por "pt"; inglês em qualquer outro caso.
case "${LANGUAGE:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pt*) GL_PT=1 ;; *) GL_PT=0 ;; esac
# msg INGLÊS PORTUGUÊS: o texto no idioma do sistema.
msg() { if [ "$GL_PT" -eq 1 ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }
fail() { echo "FastPad: $1" >&2; exit 1; }

ours() { [ ! -e "$1" ] || grep -Fq "$MARK" "$1"; }

# A pasta do FastPad instalado no sistema, se há um.
installed_folder() {
    for folder in /usr/lib/fastpad /usr/local/lib/fastpad; do
        [ ! -e "${FASTPAD_SYSTEM_ROOT:-}$folder/monitor_main.py" ] || { printf '%s' "${FASTPAD_SYSTEM_ROOT:-}$folder"; return 0; }
    done
    return 1
}

retire() { /bin/sh "$LIB/resources/setup/retire-appimage.sh"; }

# Instalado depois do AppImage: os arquivos daqui valeriam no lugar dos dele.
hand_over() {
    { [ -e "$UNIT" ] || [ -e "$AUTOSTART" ]; } && ours "$UNIT" && ours "$AUTOSTART" || return 0
    retire
    "$1/start-service.sh" || true
}

# Escreve os dois arquivos; devolve 1 se a unidade já estava em dia.
write_files() {
    VERSION="$(sed -n 's/^APP_VERSION = "\(.*\)"$/\1/p' "$LIB/app_info.py")"
    # Nos dois formatos "%" é especial; entre aspas, também a barra invertida e as aspas (e, no .desktop, "$" e "`").
    PLAIN="$(printf '%s' "$APPIMAGE" | sed 's/%/%%/g')"
    UNIT_PATH="$(printf '%s' "$PLAIN" | sed 's/[\\"]/\\&/g')"
    EXEC_PATH="$(printf '%s' "$PLAIN" | sed 's/[\\"$`]/\\&/g; s/\\/\\\\/g')"
    export MARK VERSION PLAIN UNIT_PATH EXEC_PATH
    mkdir -p "$(dirname "$UNIT")" "$(dirname "$AUTOSTART")"
    awk 'NR == 1 { print ENVIRON["MARK"] " " ENVIRON["VERSION"] }
         /^ExecStart=/ { print "ExecStart=\"" ENVIRON["UNIT_PATH"] "\" monitor"; next }
         { print }
         /^\[Unit\]/ { print "ConditionFileIsExecutable=" ENVIRON["PLAIN"] }' "$LIB/fastpad.service" > "$UNIT.new"
    awk 'NR == 1 { print ENVIRON["MARK"] }
         /^Exec=/ { print "Exec=\"" ENVIRON["EXEC_PATH"] "\" --start-service"; next }
         { print }' "$LIB/fastpad-autostart.desktop" > "$AUTOSTART.new"
    mv "$AUTOSTART.new" "$AUTOSTART"
    if cmp -s "$UNIT.new" "$UNIT"; then rm -f "$UNIT.new"; return 1; fi
    mv "$UNIT.new" "$UNIT"
}

install_service() {
    [ -n "${APPIMAGE:-}" ] || fail "$(msg "run this from the .AppImage file." "rode isto pelo arquivo .AppImage.")"
    if installed="$(installed_folder)"; then
        hand_over "$installed"
        fail "$(msg "FastPad is already installed on this system, and its service stays in charge." "o FastPad já está instalado neste sistema, e o serviço dele continua valendo.")"
    fi
    { ours "$UNIT" && ours "$AUTOSTART"; } || \
        fail "$(msg "there is already another fastpad.service in your folder; nothing was changed." "já existe outro fastpad.service na sua pasta; nada foi mudado.")"
    command -v systemctl >/dev/null 2>&1 || fail "$(msg "systemd was not found." "systemd não encontrado.")"
    # Em dia: abrir o AppImage não religa o que o usuário desligou; `install-service`, sim. O que já roda fica como está:
    # o start-service.sh o reinicia, e com ele se fechariam os programas abertos pelo Launcher.
    write_files || {
        [ "$1" = ensure ] && return
        if systemctl --user is-active --quiet fastpad.service; then systemctl --user enable fastpad.service; return; fi
        "$LIB/start-service.sh"; return
    }
    # Só reinicia se já rodava: é a versão anterior, ou o arquivo no lugar antigo.
    systemctl --user daemon-reload
    systemctl --user try-restart fastpad.service || true
    "$LIB/start-service.sh"
}

case "${1:-}" in
    ensure) [ -e "$REMOVED" ] || install_service ensure ;;
    install-service) install_service install-service
        rm -f "$REMOVED"
        echo "FastPad: $(msg "the controller monitor starts with your session." "o monitor de controles inicia com a sua sessão.")" ;;
    remove-service)
        { ours "$UNIT" && ours "$AUTOSTART"; } || \
            fail "$(msg "this fastpad.service was not created by the AppImage; nothing was changed." "este fastpad.service não foi criado pelo AppImage; nada foi mudado.")"
        retire
        mkdir -p "$(dirname "$REMOVED")"
        : > "$REMOVED"
        echo "FastPad: $(msg "service removed. Your settings were kept." "serviço removido. Suas configurações foram mantidas.")" ;;
    start-service)
        if installed="$(installed_folder)"; then hand_over "$installed"; exit 0; fi
        exec "$LIB/start-service.sh" ;;
    *) fail "ensure | install-service | remove-service | start-service" ;;
esac
