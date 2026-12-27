"""O que as telas de login e bloqueio mostram do computador: nome e símbolo do sistema, bateria e rede."""
from __future__ import annotations

from system import machine_status
from ..gtk import GLib, Gtk

STATUS_SECONDS = 20


# Distribuições cujo símbolo, nos temas de ícones, não tem o nome do `ID` do /etc/os-release.
THEME_NAMES = {"arch": "archlinux", "linuxmint": "linux-mint", "kali": "kali-linux", "alt": "alt-linux", "bodhi": "bodhi-linux",
               "linuxlite": "linux-lite", "pop": "pop-os", "opensuse-leap": "opensuse", "opensuse-tumbleweed": "opensuse"}


def system_icons(key, logo):
    """Onde procurar o símbolo da distribuição, do melhor para o pior. O da que serviu de base não entra: seria a marca de outra."""
    name = THEME_NAMES.get(key, key)
    own = (f"{key}-logo-badge", logo, f"distributor-logo-{name}", f"{name}-logo", f"{name}-logo-icon", f"{key}-logo") if key else (logo,)
    return [icon for icon in dict.fromkeys((*own, "distributor-logo")) if icon]


def system_identity():
    """Nome e símbolo do sistema, de /etc/os-release. O símbolo é o do tema de ícones instalado."""
    theme = Gtk.IconTheme.get_default()
    icons = system_icons(GLib.get_os_info("ID") or "", GLib.get_os_info("LOGO") or "")
    return {"system": GLib.get_os_info("NAME") or "", "system_icon": next((icon for icon in icons if theme.has_icon(icon)), "")}


def machine_state():
    return {"battery": machine_status.battery(), "network": machine_status.connected()}
