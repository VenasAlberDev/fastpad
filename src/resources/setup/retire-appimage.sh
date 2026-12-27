# shellcheck shell=sh
# Sem "#!": roda pelo /bin/sh, como o setup.sh ao lado.
# Retira o serviço e o autostart que o AppImage criou na pasta do usuário (tools/appimage/service.sh). Têm os mesmos nomes dos
# do FastPad instalado no sistema e valem no lugar deles: sem isto, o instalado nunca iniciaria. Roda como o usuário; só mexe
# no que tem a marca do AppImage.
set -u
MARK="# FastPad AppImage"
UNIT="${HOME:?}/.config/systemd/user/fastpad.service"
AUTOSTART="${HOME:?}/.config/autostart/fastpad-autostart.desktop"
ours() { [ -f "$1" ] && grep -Fq "$MARK" "$1"; }

if ours "$UNIT"; then
    systemctl --user disable --now fastpad.service >/dev/null 2>&1 || true
    rm -f "$UNIT"
    systemctl --user daemon-reload || true
fi
if ours "$AUTOSTART"; then rm -f "$AUTOSTART"; fi
exit 0
