#!/bin/sh
# Install FastPad through APT/DPKG when available; otherwise use a
# manifest-tracked /usr/local installation with a matching uninstaller.
# Antes da 1.0.0 o programa se chamava Gamepad Launcher (pacote gamepad-launcher, instalação manual em
# /usr/local/lib/gamepad-launcher): a instalação antiga sai, sem tocar nos dados; o programa copia a pasta
# ~/.config/controller-launcher para ~/.config/fastpad ao iniciar.
set -eu
ROOT="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
# Idioma das mensagens, o mesmo que o programa usa: o primeiro definido de LANGUAGE, LC_ALL,
# LC_MESSAGES e LANG. Português quando começa por "pt"; inglês em qualquer outro caso.
case "${LANGUAGE:-${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}}" in pt*) GL_PT=1 ;; *) GL_PT=0 ;; esac
# msg INGLÊS PORTUGUÊS: o texto no idioma do sistema.
msg() { if [ "$GL_PT" -eq 1 ]; then printf '%s' "$2"; else printf '%s' "$1"; fi; }

LOG=""
fail() {
    printf '\nFastPad: %s %s\n' "$(msg ERROR: ERRO:)" "$1" >&2
    [ -z "$LOG" ] || printf '%s %s\n' "$(msg Details: Detalhes:)" "$LOG" >&2
    exit 1
}
info() { printf '%s\n' "$1"; [ -z "$LOG" ] || printf '== %s\n' "$1" >> "$LOG"; }
# Saída de cada etapa só no log; se a etapa falhar, o fim dela aparece no terminal.
run() {
    printf '\n$ %s\n' "$*" >> "$LOG"
    "$@" >> "$LOG" 2>&1 && return 0
    tail -n 25 "$LOG" >&2
    return 1
}
# ask PERGUNTA PADRÃO(s|n): 0 = sim. Sem resposta possível (entrada fechada), para sem instalar.
ask() {
    [ "$ASSUME_YES" = no ] || return 0
    if [ "$2" = s ]; then printf '%s %s ' "$1" "$(msg '[Y/n]' '[S/n]')"; else printf '%s %s ' "$1" "$(msg '[y/N]' '[s/N]')"; fi
    read -r ANSWER || { printf '\n'; fail "$(msg "no answer; nothing was installed. Use --yes to install without questions." "sem resposta; nada foi instalado. Use --yes para instalar sem perguntas.")"; }
    case "${ANSWER:-$2}" in [SsYy]*) return 0 ;; *) return 1 ;; esac
}
cancel() { info "$(msg "Cancelled: nothing was changed." "Cancelado: nada foi alterado.")"; exit 0; }

ASSUME_YES=no
case "${1:-}" in
    "") ;;
    -y|--yes) ASSUME_YES=yes ;;
    *) echo "$(msg Usage: Uso:) ./install.sh [--yes]" >&2; exit 2 ;;
esac

[ "$(id -u)" -ne 0 ] || fail "$(msg "run as a normal user; the installer will ask for privileges when needed." "execute como usuário normal; o instalador solicitará privilégios quando necessário.")"
command -v sudo >/dev/null 2>&1 || fail "$(msg "sudo not found. Install sudo or run the manual installation as administrator." "sudo não encontrado. Instale sudo ou execute a instalação manual como administrador.")"

LOG_DIR="$HOME/.local/state/fastpad"
mkdir -p "$LOG_DIR" && : > "$LOG_DIR/install.log" || fail "$(msg "could not write to $LOG_DIR." "não foi possível gravar em $LOG_DIR.")"
LOG="$LOG_DIR/install.log"

OS_ID=unknown
OS_NAME=unknown
OS_LIKE=""
if [ -r /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    OS_ID=${ID:-unknown}
    OS_NAME=${PRETTY_NAME:-${NAME:-unknown}}
    OS_LIKE=${ID_LIKE:-}
fi
printf 'System: %s (ID=%s%s)\n' "$OS_NAME" "$OS_ID" "${OS_LIKE:+, ID_LIKE=$OS_LIKE}" >> "$LOG"

# Instalação manual do Gamepad Launcher (o nome de antes da 1.0.0): sai pelo próprio desinstalador, que pede o sudo e
# nunca apaga os dados. DESTDIR (só para testes): onde procurar a instalação antiga.
OLD_MANUAL_UNINSTALLER="${DESTDIR:-}/usr/local/lib/gamepad-launcher/uninstall.sh"
if [ -r "${DESTDIR:-}/usr/local/share/gamepad-launcher/install-manifest.txt" ] && [ -f "$OLD_MANUAL_UNINSTALLER" ]; then
    info "$(msg "FastPad replaces Gamepad Launcher: its manual installation in /usr/local will be removed (your settings are kept)." "O FastPad substitui o Gamepad Launcher: a instalação manual dele em /usr/local será removida (suas configurações são mantidas).")"
    ask "$(msg "Continue?" "Continuar?")" s || cancel
    run /bin/sh "$OLD_MANUAL_UNINSTALLER" || fail "$(msg "the old manual installation could not be removed. Nothing was installed." "não foi possível remover a instalação manual antiga. Nada foi instalado.")"
fi

if command -v apt-get >/dev/null 2>&1 && \
   command -v dpkg-deb >/dev/null 2>&1 && \
   command -v dpkg-query >/dev/null 2>&1 && \
   command -v dpkg >/dev/null 2>&1; then
    for tool in chmod mktemp; do
        command -v "$tool" >/dev/null 2>&1 || fail "$(msg "required tool missing: $tool" "ferramenta obrigatória ausente: $tool")"
    done

    TMPDIR_BUILD="$(mktemp -d "${TMPDIR:-/tmp}/fastpad-build.XXXXXX")"
    cleanup() { rm -rf -- "$TMPDIR_BUILD"; }
    trap cleanup EXIT HUP INT TERM
    DEB="$TMPDIR_BUILD/fastpad.deb"

    run /bin/sh "$ROOT/tools/build-deb.sh" "$DEB" || fail "$(msg "building the .deb failed. No installation was started." "a construção do .deb falhou. Nenhuma instalação foi iniciada.")"
    [ -s "$DEB" ] || fail "$(msg "the .deb file was not created or is empty." "o arquivo .deb não foi criado ou está vazio.")"
    [ "$(dpkg-deb -f "$DEB" Package 2>/dev/null)" = fastpad ] || fail "$(msg "the generated package has the wrong name." "o pacote gerado tem nome incorreto.")"
    chmod 0755 "$TMPDIR_BUILD"
    chmod 0644 "$DEB"

    # Com a mesma versão já instalada, o APT responde "já é a versão mais nova" e não troca arquivo nenhum,
    # mesmo que o código tenha mudado: por isso a pergunta e o --reinstall.
    NEW_VERSION="$(dpkg-deb -f "$DEB" Version)"
    OLD_VERSION=""
    if [ "$(dpkg-query -W -f='${db:Status-Status}' fastpad 2>/dev/null || true)" = installed ]; then
        OLD_VERSION="$(dpkg-query -W -f='${Version}' fastpad 2>/dev/null || true)"
    fi
    APT_OPTION=""
    # Pacote do Gamepad Launcher (o nome de antes da 1.0.0): o fastpad declara Conflicts/Replaces, e o APT o tira na
    # mesma operação (remove, nunca purge; o prerm dele para o serviço). Até a 1.0.0~beta.1, o prerm apagava os dados.
    OLD_PACKAGE=""
    REMOVE_OPTION=--no-remove
    if [ "$(dpkg-query -W -f='${db:Status-Status}' gamepad-launcher 2>/dev/null || true)" = installed ]; then
        OLD_PACKAGE_VERSION="$(dpkg-query -W -f='${Version}' gamepad-launcher 2>/dev/null || true)"
        if [ -z "$OLD_PACKAGE_VERSION" ] || dpkg --compare-versions "$OLD_PACKAGE_VERSION" lt 1.0.0~beta.2; then
            fail "$(msg "the installed Gamepad Launcher (${OLD_PACKAGE_VERSION:-unknown}) would delete your data when removed. Copy ~/.config/controller-launcher to a safe place and remove the package gamepad-launcher before installing FastPad." "o Gamepad Launcher instalado (${OLD_PACKAGE_VERSION:-desconhecida}) apagaria seus dados ao ser removido. Copie ~/.config/controller-launcher para um lugar seguro e remova o pacote gamepad-launcher antes de instalar o FastPad.")"
        fi
        OLD_PACKAGE=gamepad-launcher-
        REMOVE_OPTION=""
        info "$(msg "FastPad replaces Gamepad Launcher $OLD_PACKAGE_VERSION: the package gamepad-launcher will be removed. Your settings are copied to ~/.config/fastpad at the first start, and the old folder is kept." "O FastPad substitui o Gamepad Launcher $OLD_PACKAGE_VERSION: o pacote gamepad-launcher será removido. Suas configurações são copiadas para ~/.config/fastpad na primeira partida, e a pasta antiga é mantida.")"
        ask "$(msg "Continue?" "Continuar?")" s || cancel
    fi
    if [ -z "$OLD_VERSION" ]; then
        info "FastPad: $(msg "installing version $NEW_VERSION." "instalando a versão $NEW_VERSION.")"
    elif [ "$OLD_VERSION" = "$NEW_VERSION" ]; then
        info "FastPad: $(msg "version $NEW_VERSION is already installed." "a versão $NEW_VERSION já está instalada.")"
        ask "$(msg "Reinstall with the files from this folder?" "Reinstalar com os arquivos desta pasta?")" s || cancel
        APT_OPTION=--reinstall
    elif dpkg --compare-versions "$OLD_VERSION" gt "$NEW_VERSION"; then
        info "FastPad: $(msg "a newer version ($OLD_VERSION) is already installed; this folder has $NEW_VERSION." "já está instalada uma versão superior ($OLD_VERSION); esta pasta tem a $NEW_VERSION.")"
        ask "$(msg "Go back to the older version?" "Voltar para a versão anterior?")" n || cancel
        APT_OPTION=--allow-downgrades
    else
        info "FastPad: $(msg "updating from version $OLD_VERSION to $NEW_VERSION." "atualizando da versão $OLD_VERSION para a $NEW_VERSION.")"
    fi

    # A saída do APT vai para o log, então uma pergunta dele ficaria invisível: ele roda com -y, e quem pergunta
    # sobre pacotes adicionais é este script. --no-remove: o APT para em vez de remover algum pacote; sem ele só
    # quando o pacote antigo sai, e então a simulação confere que ele é o único removido.
    # shellcheck disable=SC2086
    SIMULATION="$(LC_ALL=C apt-get -s install $REMOVE_OPTION $APT_OPTION "$DEB" $OLD_PACKAGE 2>/dev/null || true)"
    REMOVED="$(printf '%s\n' "$SIMULATION" | sed -n 's/^Remv \([^ ]*\).*/\1/p' | grep -vx gamepad-launcher | tr '\n' ' ' || true)"
    [ -z "$REMOVED" ] || fail "$(msg "APT would also remove: $REMOVED. Nothing was installed." "o APT também removeria: $REMOVED. Nada foi instalado.")"
    EXTRA="$(printf '%s\n' "$SIMULATION" | sed -n 's/^Inst \([^ ]*\).*/\1/p' | grep -vx fastpad | tr '\n' ' ' || true)"
    if [ -n "$EXTRA" ]; then
        info "$(msg "System packages that will also be installed or updated: $EXTRA" "Pacotes do sistema que também serão instalados ou atualizados: $EXTRA")"
        ask "$(msg "Continue?" "Continuar?")" s || cancel
    fi
    info "$(msg "Installing (sudo may ask for your password)..." "Instalando (o sudo pode pedir a sua senha)...")"
    # shellcheck disable=SC2086
    run sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y $REMOVE_OPTION $APT_OPTION "$DEB" $OLD_PACKAGE || \
        fail "$(msg "APT/DPKG did not finish the installation. See the messages above." "APT/DPKG não concluiu a instalação. Consulte as mensagens acima.")"

    STATUS="$(dpkg-query -W -f='${db:Status-Status}' fastpad 2>/dev/null || true)"
    VERSION="$(dpkg-query -W -f='${Version}' fastpad 2>/dev/null || true)"
    EXPECTED="$(dpkg-deb -f "$DEB" Version)"
    [ "$STATUS" = installed ] || fail "$(msg "DPKG does not confirm the package as installed (status: ${STATUS:-unknown})." "DPKG não confirma o pacote como instalado (status: ${STATUS:-desconhecido}).")"
    [ "$VERSION" = "$EXPECTED" ] || fail "$(msg "the installed version does not match the built package." "a versão instalada não corresponde ao pacote construído.")"

    # Sem lista de arquivos: o dpkg confere cada arquivo do pacote que acabou de instalar
    # (ausente ou com md5sum diferente aparece na saída padrão). Avisos do dpkg (stderr)
    # vão para o log e não contam como arquivo com problema.
    VERIFY="$(dpkg --verify fastpad 2>> "$LOG")" || fail "$(msg "dpkg --verify failed." "dpkg --verify falhou.")"
    [ -z "$VERIFY" ] || fail "$(msg "package files missing or changed:" "arquivos do pacote ausentes ou alterados:")
$VERIFY"
    info "[OK] $(msg "Files installed and verified." "Arquivos instalados e conferidos.")"

    run /usr/bin/fastpad-monitor --check || fail "$(msg "the diagnostic failed. The package was installed, but it will not be declared working." "o diagnóstico falhou. O pacote foi instalado, mas não será declarado funcional.")"
    info "[OK] $(msg "Diagnostic." "Diagnóstico.")"

    if [ -n "${XDG_RUNTIME_DIR:-}" ] && [ -S "${XDG_RUNTIME_DIR}/bus" ] && \
       command -v systemctl >/dev/null 2>&1 && systemctl --user show-environment >/dev/null 2>&1; then
        if ! run /usr/lib/fastpad/start-service.sh; then
            systemctl --user status fastpad.service --no-pager -l >&2 || true
            journalctl --user -u fastpad.service -n 80 --no-pager -o cat >&2 || true
            fail "$(msg "the service did not start correctly. See the diagnostic above." "o serviço não iniciou corretamente. Consulte o diagnóstico acima.")"
        fi
        ACTIVE_STATE="$(systemctl --user show -p ActiveState --value fastpad.service 2>/dev/null || true)"
        SUB_STATE="$(systemctl --user show -p SubState --value fastpad.service 2>/dev/null || true)"
        [ "$ACTIVE_STATE" = active ] && [ "$SUB_STATE" = running ] || fail "$(msg "the service did not stay active (ActiveState=$ACTIVE_STATE, SubState=$SUB_STATE)." "o serviço não permaneceu ativo (ActiveState=$ACTIVE_STATE, SubState=$SUB_STATE).")"
        systemctl --user is-enabled --quiet fastpad.service || fail "$(msg "the service is not enabled for the next logins." "o serviço não está habilitado para os próximos logins.")"
        info "[OK] $(msg "Service active." "Serviço ativo.")"
    else
        info "$(msg "The service will start at the next graphical login." "O serviço começará no próximo login gráfico.")"
    fi
else
    info "FastPad: $(msg "no APT/DPKG; installing in /usr/local (sudo may ask for your password)..." "sem APT/DPKG; instalando em /usr/local (o sudo pode pedir a sua senha)...")"
    [ -x "$ROOT/tools/install-manual.sh" ] || fail "$(msg "tools/install-manual.sh is missing from the source code." "tools/install-manual.sh não está presente no código-fonte.")"
    run sudo "$ROOT/tools/install-manual.sh" "$ROOT" || fail "$(msg "the manual installation failed. See the messages above." "a instalação manual falhou. Consulte as mensagens acima.")"
fi

info "$(msg "Installation finished. Details: $LOG" "Instalação concluída. Detalhes: $LOG")"
