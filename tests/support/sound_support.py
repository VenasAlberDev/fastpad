"""Anota os sons pedidos pelas telas, no lugar de tocá-los."""
from __future__ import annotations

from unittest import mock

from system.sounds import PLAYER


def record_sounds(test):
    """Durante o `test`, os sons pedidos vão para uma lista; devolve `heard()`, que a lê e a esvazia."""
    played = []

    def play(event):
        if event is not None:
            PLAYER.requested += 1           # como no tocador: é por aqui que um item sabe que a ação já soou
            played.append(event)
    patch = mock.patch.object(PLAYER, "play", play)
    patch.start()
    test.addCleanup(patch.stop)

    def heard():
        now, played[:] = list(played), []
        return now
    return heard
