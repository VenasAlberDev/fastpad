"""Seção "Sons": ligar e escolher o volume. Vale na hora, e o som de cada mudança já é a amostra."""
from __future__ import annotations

from i18n import _
from input.sounds import DEFAULT_VOLUME, VOLUME_MAX, VOLUME_MIN
from system.sounds import PLAYER
from ui.common.dialogs import UI_GAP_M
from ui.components.section import Section
from ui.components.slider import Slider
from ui.components.switch import Switch
from ui.gtk import Gtk


class SoundsSectionMixin:
    def _build_sounds_section(self, root):
        self.sounds_section = Section(_("Sounds"))
        self.sounds_enabled = Switch(_("Play sounds"), self.data["sounds_enabled"], self._switch_sounds)
        self.sounds_enabled.set_halign(Gtk.Align.START)
        self.sounds_section.pack_start(self.sounds_enabled, False, False, 0)

        self.sounds_volume = Slider(self.data["sounds_volume"], VOLUME_MIN, VOLUME_MAX, stride=5,
                                    mark=DEFAULT_VOLUME, size=(320, -1))
        self.sounds_volume.connect("value-changed", self._use_sounds)
        # Arrastando, uma amostra só, ao soltar; pelo controle, cada passo já faz o som da navegação.
        self.sounds_volume.connect("button-release-event", lambda *_args: PLAYER.play("click"))
        row = Gtk.Box(spacing=UI_GAP_M)
        row.pack_start(Gtk.Label(label=_("Volume"), xalign=0), False, False, 0)
        row.pack_start(self.sounds_volume, False, False, 0)
        self.sounds_section.pack_start(row, False, False, 0)
        root.pack_start(self.sounds_section, False, False, 0)

    def collect_sounds_config(self):
        return {"sounds_enabled": self.sounds_enabled.get_active(), "sounds_volume": self.sounds_volume.percent}

    def _switch_sounds(self, switch):
        if not switch.get_active():
            PLAYER.play("switch_off")           # antes de calar: esta chave soa nos dois sentidos
        self._use_sounds()

    def _use_sounds(self, *_args):
        PLAYER.configure(self.collect_sounds_config())
