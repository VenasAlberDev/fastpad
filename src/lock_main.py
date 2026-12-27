#!/usr/bin/env python3
"""Ponto de entrada da tela de bloqueio: fica na sessão da pessoa e veste o bloqueio do Cinnamon sempre que ele aparece."""
from __future__ import annotations

import argparse
import logging
import os
import signal
import sys

import logging_setup
import paths

LOG = logging.getLogger("fastpad.lock")


def main(argv=None) -> int:
    argparse.ArgumentParser(description=__doc__.splitlines()[0]).parse_args(argv)
    logging_setup.configure_logging(paths.log_dir() / "lock.log", debug=False, max_bytes=512 * 1024, backup_count=1)
    os.environ["NO_AT_BRIDGE"] = "1"        # antes do GTK: a senha mostrada nesta tela não vai para a acessibilidade
    import i18n
    from config.store import STORE
    from system.instance import lock_screen_lock
    held = lock_screen_lock()
    if held is None:
        LOG.error("The lock screen is already running")
        return 1
    try:
        i18n.set_language(STORE.load()["language"])         # antes das telas: os textos fixos são traduzidos na importação
        from system.mouse_emitter import XTestEmitter
        from system.sounds import PLAYER
        from system.system_setup import LOGIN_ON_BUTTON, login_choice
        from ui.gtk import Gtk
        from ui.login.lock_window import LockWatcher
        pointer = XTestEmitter(make_wheel=lambda: None)

        def wake_display():
            """Um passo do ponteiro e de volta: o monitor apagado acende como com o mouse."""
            pointer.move(1, 0)
            pointer.move(-1, 0)
        watcher = LockWatcher(wake_display=wake_display, wallpaper=lambda: STORE.load()["login_background"],
                              on_button=lambda: login_choice() == LOGIN_ON_BUTTON,
                              on_locked=lambda: PLAYER.configure(STORE.load()))
    except Exception:
        LOG.exception("The lock screen could not start; the original one keeps working")
        return 1
    signal.signal(signal.SIGTERM, lambda *_signal: Gtk.main_quit())
    signal.signal(signal.SIGINT, lambda *_signal: Gtk.main_quit())
    Gtk.main()
    watcher.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
