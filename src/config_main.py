#!/usr/bin/env python3
"""Ponto de entrada do configurador: opções, log, lock da janela e laço do GTK."""
from __future__ import annotations

import argparse
import logging
import os
import sys

import i18n
from i18n import _

try:
    from ui.gtk import GLib, Gtk
except Exception as exc:
    print(_(
        "ERROR: could not load GTK 3/GDK 3 for the settings window. "
        "On Debian/Ubuntu/Mint, install: sudo apt install python3-gi gir1.2-gtk-3.0. "
        "Technical details: {error}").format(error=exc), file=sys.stderr,
    )
    raise SystemExit(1)

try:
    from app_info import APP_VERSION
    import logging_setup
    import paths
    from config.store import ConfigStore, migrate_legacy_folder
    from system import instance, open_screen, system_setup
    from system.sounds import PLAYER
except Exception as exc:
    print(_("ERROR: the settings window modules were not loaded: {error}").format(error=exc), file=sys.stderr)
    raise SystemExit(1)

LOG_DIR = paths.log_dir()
LOG = logging.getLogger("fastpad.config")


def configured_debug_logging():
    """Nível de log configurado. Usa um store próprio: o aviso de configuração corrompida precisa se
    repetir na leitura seguinte, quando o arquivo de log já existe."""
    return ConfigStore().load()["debug_logging"]


def configure_logging(force_debug=False):
    """Configura o log do configurador; devolve True se o nível é DEBUG."""
    debug_enabled = bool(force_debug or configured_debug_logging())
    log_path = LOG_DIR / "fastpad-config.log"
    error = logging_setup.configure_logging(
        log_path, debug=debug_enabled, max_bytes=1024 * 1024, backup_count=3)
    if error is None:
        LOG.info("Settings window diagnostic file: %s", log_path)
    else:
        LOG.error("Could not open the settings window log file", exc_info=error)
    LOG.info("Settings window %s started; level=%s", APP_VERSION, "DEBUG" if debug_enabled else "INFO")
    return debug_enabled


def load_editor():
    """A janela de configurações. Importada só depois de aplicar o idioma: os textos fixos das telas são traduzidos
    na importação."""
    try:
        from ui.config.window import Editor
    except Exception as exc:
        print(_("ERROR: the settings window modules were not loaded: {error}").format(error=exc), file=sys.stderr)
        raise SystemExit(1)
    return Editor


def main():
    migration = migrate_legacy_folder()      # antes de qualquer leitura: a pasta de dados de antes do nome FastPad
    i18n.set_language(ConfigStore().load()["language"])   # store próprio, como em configured_debug_logging
    i18n.translate_argparse()
    parser = argparse.ArgumentParser(prog="fastpad-config", description=_("Configures FastPad"))
    parser.add_argument("--device", help=_("controller event device for navigation (e.g. /dev/input/event24)"))
    parser.add_argument("--edit-app-index", type=int, help=_("opens the launcher entry editor directly at the given index"))
    parser.add_argument(instance.BLUETOOTH_OPTION, action="store_true",
                        help=_("opens the Bluetooth devices window directly"))
    parser.add_argument(instance.SETUP_OPTION, action="store_true", help=_("opens the Prepare the system window directly"))
    parser.add_argument("--input-mode", choices=("keyboard", "gamepad"),
                        help=_("initial input mode of the hints (inherited from the Launcher that opened this window)"))
    parser.add_argument("--debug", action="store_true", help=_("logs detailed focus, navigation and closing events"))
    parser.add_argument("--prepare", metavar="ITEMS", help=_(
        "installs from the terminal what is missing in the system, comma-separated: {items}").format(
            items=", ".join(system_setup.CHOICES)))
    parser.add_argument("--undo-prepare", metavar="ITEMS", nargs="?", const="", help=_(
        "removes the keyboard permission and the Bluetooth service installed by --prepare, or only the given items"))
    # Ocultas: a janela reaberta depois de trocar o idioma, com a trava herdada do processo anterior.
    parser.add_argument("--focus", choices=("language",), help=argparse.SUPPRESS)
    parser.add_argument("--config-lock-fd", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    for action, given in (("undo", args.undo_prepare), ("install", args.prepare)):
        if given is None:
            continue
        items = [item.strip() for item in given.split(",") if item.strip()]
        if (not items and action == "install") or set(items) - set(system_setup.CHOICES):
            parser.error(_("--prepare accepts: {items}").format(items=", ".join(system_setup.CHOICES)))
        return system_setup.run_in_terminal(action, items if action == "install" else [system_setup.item_name(item) for item in items])
    configure_logging(force_debug=bool(args.debug))
    if migration:
        LOG.log(*migration)
    Editor = load_editor()
    if args.config_lock_fd is not None:
        config_lock_fd = instance.adopt_config_window_lock(args.config_lock_fd)
    else:
        config_lock_fd = instance.acquire_config_window_lock()
    editor = None
    try:
        editor = Editor(device_path=args.device, edit_app_index=args.edit_app_index, input_mode=args.input_mode,
                        focus=args.focus, open_bluetooth=bool(args.bluetooth), open_setup=bool(args.system_setup))
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, open_screen.TOGGLE_SIGNAL, editor.toggle_by_shortcut)
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, open_screen.RAISE_SIGNAL, editor.bring_back)
        open_screen.announce(config_lock_fd)
        LOG.info("CONFIG_WINDOW gtk-main-enter")
        Gtk.main()
        LOG.info("CONFIG_WINDOW gtk-main-exit")
    finally:
        if editor is None or not editor.restart_for_language:
            instance.close_config_window_lock()
            PLAYER.drain()          # a trava já foi solta; o processo só espera o último som
    if editor.restart_for_language:
        # A trava passa ao processo novo pelo exec: solta, o atalho global abriria o Launcher enquanto ele carrega.
        LOG.info("Reopening the settings window in the new language")
        lock_fd = instance.hand_over_config_window_lock()
        try:
            instance.replace_current_process(instance.config_restart_command(
                editor.input_tracker.mode, args.device, bool(args.debug), lock_fd=lock_fd))
        except OSError:
            LOG.exception("Could not reopen the settings window")
            if lock_fd is not None:
                os.close(lock_fd)
            return 1
    return 0        # também o editor de um iniciador fechado pelo atalho: o Launcher por baixo volta, como no Cancelar


if __name__ == "__main__":
    raise SystemExit(main())
