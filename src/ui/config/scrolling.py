"""Rolagem da página: até o foco, pela roda sobre as tabelas e pelo analógico direito; e o som dela."""
from __future__ import annotations

import logging
import time

from input.gamepad import right_stick_scroll_speed
from input.sounds import SCROLL_PIXELS, SCROLL_SECONDS
from system.sounds import PLAYER
from ui.common import timers
from ui.gtk import Gdk, GLib, Gtk

LOG = logging.getLogger("fastpad.config")


class ScrollingMixin:
    def animate_scroll_to(self, target):
        adjustment = self.settings_scroll.get_vadjustment()
        lower = adjustment.get_lower()
        maximum = max(lower, adjustment.get_upper() - adjustment.get_page_size())
        target = max(lower, min(maximum, float(target)))
        self.scroll_animation_source = timers.cancel(self.scroll_animation_source)
        self.scroll_animation_state = {
            "start": adjustment.get_value(),
            "target": target,
            "started": time.monotonic(),
            "duration": 0.22,
        }
        self.scroll_animation_source = GLib.timeout_add(16, self._scroll_animation_tick)

    def _scroll_animation_tick(self):
        state = self.scroll_animation_state
        if state is None:
            self.scroll_animation_source = None
            return GLib.SOURCE_REMOVE
        progress = min(1.0, (time.monotonic() - state["started"]) / state["duration"])
        eased = 1.0 - (1.0 - progress) ** 3
        value = state["start"] + (state["target"] - state["start"]) * eased
        self.settings_scroll.get_vadjustment().set_value(value)
        if progress >= 1.0:
            self.settings_scroll.get_vadjustment().set_value(state["target"])
            self.scroll_animation_state = None
            self.scroll_animation_source = None
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE

    SCROLL_MARGIN = 16        # folga visível acima/abaixo do widget focado
    SCROLL_END_ZONE = 48      # se só restam margens/padding abaixo do widget, vai até o fim

    def scroll_target_for(self, widget):
        """Valor de rolagem que deixa `widget` totalmente visível (ou None se já está)."""
        position = widget.translate_coordinates(self.settings_content, 0, 0)
        if position is None:
            return None
        y = position[1]
        height = max(1, widget.get_allocated_height())
        adjustment = self.settings_scroll.get_vadjustment()
        lower = adjustment.get_lower()
        page = adjustment.get_page_size()
        maximum = max(lower, adjustment.get_upper() - page)
        content_height = self.settings_content.get_allocated_height()
        value = adjustment.get_value()
        # Pontas: o primeiro bloco (título/tabela) volta ao topo; a última linha vai ao fim,
        # senão sobrariam alguns pixels só alcançáveis com o mouse ou o analógico direito.
        if widget in (self.help_button, self.view) or y <= self.SCROLL_MARGIN * 2:
            return lower
        if content_height - (y + height) <= self.SCROLL_END_ZONE:
            return maximum
        if y - self.SCROLL_MARGIN < value:
            return max(lower, y - self.SCROLL_MARGIN)
        if y + height + self.SCROLL_MARGIN > value + page:
            return min(maximum, y + height + self.SCROLL_MARGIN - page)
        return None

    def ensure_widget_visible(self, widget):
        """Scroll the content smoothly so the focused widget is fully visible."""
        if widget is None or not self._widget_is_descendant(widget, self.settings_scroll):
            return GLib.SOURCE_REMOVE
        try:
            target = self.scroll_target_for(widget)
            if target is not None and abs(target - self.settings_scroll.get_vadjustment().get_value()) > 0.5:
                self.animate_scroll_to(target)
        except Exception:
            LOG.debug("Failed to compute the scroll for the focus", exc_info=True)
        return GLib.SOURCE_REMOVE

    def _forward_wheel_to_page(self, *widgets):
        """0.11.1/0.11.2: a roda sobre as TABELAS (cabeçalho incluído) não passa mais pela área rolável
        aninhada da tabela: o evento vira rolagem direta da PÁGINA (mesmo passo da roda do GTK, proporcional
        ao delta do touchpad; sem a inércia do GTK só nessas duas áreas). Relato: o "pulo" só acontecia com a roda e o ponteiro parado no cabeçalho de uma tabela."""
        for widget in widgets:
            widget.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
            widget.connect("scroll-event", self.on_table_scroll)

    def on_table_scroll(self, widget, event):
        scroller = widget if isinstance(widget, Gtk.ScrolledWindow) else widget.get_parent()
        inner = scroller.get_vadjustment() if isinstance(scroller, Gtk.ScrolledWindow) else None
        if inner is not None and inner.get_upper() > inner.get_page_size() + 1.0:
            return False          # tabela com mais linhas que a área: ela rola por dentro (comportamento normal)
        adjustment = self.settings_scroll.get_vadjustment()
        step = max(1.0, adjustment.get_page_size()) ** (2.0 / 3.0)         # o mesmo passo da roda do GTK
        direction = getattr(event, "direction", None)
        if direction == Gdk.ScrollDirection.SMOOTH:
            delta = float(getattr(event, "delta_y", 0.0)) * step
        elif direction == Gdk.ScrollDirection.UP:
            delta = -step
        elif direction == Gdk.ScrollDirection.DOWN:
            delta = step
        else:
            return False          # horizontal: segue o caminho normal
        if self.scroll_animation_source:
            self.scroll_animation_source = timers.cancel(self.scroll_animation_source)
            self.scroll_animation_state = None
        if abs(delta) > 0.0:
            maximum = max(adjustment.get_lower(), adjustment.get_upper() - adjustment.get_page_size())
            adjustment.set_value(max(adjustment.get_lower(), min(maximum, adjustment.get_value() + delta)))
        return True

    def on_settings_scroll(self, _widget, event):
        """Let GTK handle wheel/trackpad deltas for continuous, kinetic scrolling."""
        if self.scroll_animation_source:
            self.scroll_animation_source = timers.cancel(self.scroll_animation_source)
            self.scroll_animation_state = None
        # Consuming these events and converting them to fixed pixel jumps caused
        # missed touchpad events and discontinuous movement on some GTK devices.
        return False

    @staticmethod
    def right_stick_scroll_speed(normalized, deadzone=0.075, pixels_per_frame=13.0):
        """Convert the right stick's vertical value into smooth scroll speed."""
        return right_stick_scroll_speed(normalized, deadzone, pixels_per_frame)

    def set_right_scroll_axis(self, normalized):
        self.right_scroll_velocity = self.right_stick_scroll_speed(normalized)
        if self.right_scroll_velocity and self.right_scroll_source is None:
            self.right_scroll_source = GLib.timeout_add(16, self._right_stick_scroll_tick)
        return GLib.SOURCE_REMOVE

    def _right_stick_scroll_tick(self):
        if self.nav_stop.is_set() or abs(self.right_scroll_velocity) < 0.01:
            self.right_scroll_velocity = 0.0
            self.right_scroll_source = None
            return GLib.SOURCE_REMOVE
        adjustment = self.settings_scroll.get_vadjustment()
        maximum = max(adjustment.get_lower(), adjustment.get_upper() - adjustment.get_page_size())
        adjustment.set_value(max(adjustment.get_lower(), min(maximum, adjustment.get_value() + self.right_scroll_velocity)))
        return GLib.SOURCE_CONTINUE

    def on_page_resized(self, adjustment):
        """O GTK avisa do tamanho novo antes da posição que ele obrigou a mudar: essa mudança não é rolagem."""
        self.scroll_position = adjustment.get_value()

    def on_page_moved(self, adjustment):
        """O som da rolagem segue a página, e não quem a moveu: analógico, roda, touchpad e barra soam igual.

        Ficam mudas a página que acompanha o foco, porque andar já tem o seu som, e a que só mudou de tamanho."""
        before, self.scroll_position = self.scroll_position, adjustment.get_value()
        if self.scroll_animation_state is not None:
            return
        self.scroll_travel += abs(self.scroll_position - before)
        now = time.monotonic()
        if self.scroll_travel >= SCROLL_PIXELS and now - self.scroll_sounded >= SCROLL_SECONDS:
            self.scroll_travel, self.scroll_sounded = self.scroll_travel % SCROLL_PIXELS, now
            PLAYER.play("scroll")
