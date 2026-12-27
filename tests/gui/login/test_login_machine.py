"""O símbolo da distribuição, tirado do tema de ícones instalado."""
import pytest

import gui_support

gui_support.bootstrap()

from ui.login import machine  # noqa: E402


class Theme:
    def __init__(self, *icons): self.icons = icons
    def has_icon(self, name): return name in self.icons


@pytest.fixture
def identity(monkeypatch):
    def read(release, *icons):
        monkeypatch.setattr(machine.GLib, "get_os_info", release.get)
        monkeypatch.setattr(machine.Gtk.IconTheme, "get_default", lambda: Theme(*icons))
        return machine.system_identity()["system_icon"]
    return read


@pytest.mark.parametrize("release, icons, chosen", [
    ({"ID": "linuxmint"}, ("distributor-logo-linux-mint", "linuxmint-logo-badge"), "linuxmint-logo-badge"),
    ({"ID": "fedora", "LOGO": "fedora-logo-icon"}, ("fedora-logo-icon", "distributor-logo-fedora"), "fedora-logo-icon"),
    ({"ID": "arch", "LOGO": "archlinux-logo"}, ("distributor-logo-archlinux",), "distributor-logo-archlinux"),
    ({"ID": "debian"}, ("debian-logo",), "debian-logo"),
    ({"ID": "nova", "ID_LIKE": "ubuntu"}, ("distributor-logo-ubuntu", "distributor-logo"), "distributor-logo"),
    ({"ID": "nova"}, (), ""),
    ({}, ("distributor-logo",), "distributor-logo"),
])
def test_o_simbolo_e_o_da_propria_distribuicao_ou_o_generico(identity, release, icons, chosen):
    assert identity(release, *icons) == chosen
