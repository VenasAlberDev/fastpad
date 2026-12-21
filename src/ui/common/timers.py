"""Cancelamento de fontes do laço do GLib (`timeout_add`, `idle_add`)."""
from __future__ import annotations

from ..gtk import GLib


def cancel(source_id):
    """Cancela a fonte, se houver, e devolve `None`: `self.x_source = timers.cancel(self.x_source)`."""
    if source_id:
        try:
            GLib.source_remove(source_id)
        except Exception:
            pass        # já disparou ou já foi removida
    return None
