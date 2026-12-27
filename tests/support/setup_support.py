"""Raízes de sistema falsas (`FASTPAD_SYSTEM_ROOT`) para "Preparar o sistema": o resultado não depende da máquina."""
from __future__ import annotations

from pathlib import Path


def _file(path: Path, text: str = "", mode: int = 0o644) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(mode)


def bare_system(root: Path, distro: str = "ID=linuxmint\nID_LIKE=\"ubuntu debian\"\n", manager: str = "apt-get") -> Path:
    """Uma distribuição sem nada do que o FastPad usa além do gerenciador de pacotes."""
    _file(root / "etc/os-release", distro)
    if manager:
        _file(root / "usr/bin" / manager, "#!/bin/sh\n", 0o755)
    return root


def with_login(root: Path) -> Path:
    """O LightDM com a tela de login do Mint, e o FastPad instalado: onde a nossa pode entrar."""
    for path in ("usr/lib/fastpad/login_main.py", "usr/share/xgreeters/slick-greeter.desktop"):
        _file(root / path)
    _file(root / "usr/share/lightdm/lightdm.conf.d/90-slick-greeter.conf", "[Seat:*]\ngreeter-session=slick-greeter\n")
    (root / "etc/systemd/system").mkdir(parents=True, exist_ok=True)
    (root / "etc/systemd/system/display-manager.service").symlink_to("/lib/systemd/system/lightdm.service")
    return root


def prepared_system(root: Path) -> Path:
    """Com tudo, como no `.deb`."""
    bare_system(root)
    _file(root / "usr/libexec/bluetooth/bluetoothd")
    _file(root / "usr/bin/onboard", "#!/bin/sh\n", 0o755)
    _file(root / "usr/bin/cinnamon-screensaver", "#!/bin/sh\n", 0o755)
    _file(root / "etc/udev/rules.d/70-fastpad-keyboard.rules")
    _file(root / "etc/systemd/system/fastpad-bt-ssp.service", "[Unit]\n")
    return root
