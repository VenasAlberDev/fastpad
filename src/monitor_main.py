#!/usr/bin/env python3
"""Ponto de entrada do monitor e do Launcher: dependências, opções e log."""
from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import traceback
from pathlib import Path

from app_info import APP_VERSION
import i18n
from i18n import _
import logging_setup
import paths
from config.store import STORE, ConfigStore, migrate_legacy_folder
from devices.identity import controller_fingerprint, device_uniq, is_gamepad, udev_properties
from launcher.errors import StartupError
from system import instance
from system.instance import acquire_prompt_lock, release_prompt_lock
from system.open_screen import RAISE_SIGNAL, TOGGLE_SIGNAL, announce
from system.sounds import PLAYER

# Runtime integrations are loaded after logging is initialized. This lets the
# CLI report actionable dependency/typelib errors instead of a raw import traceback.
evdev = None
pyudev = None
GLib = None
Gtk = None
ControllerDialog = None       # a janela e o serviço importam evdev, pyudev e GTK
ControllerLauncher = None

LOG = logging.getLogger("fastpad")


def initialize_runtime_dependencies():
    """Load Python and GTK 3 integrations in a deterministic namespace order."""
    global evdev, pyudev, GLib, Gtk, ControllerDialog, ControllerLauncher

    missing = []
    try:
        import evdev as _evdev
        evdev = _evdev
    except ImportError as exc:
        missing.append(("python3-evdev", exc))

    try:
        import pyudev as _pyudev
        pyudev = _pyudev
    except ImportError as exc:
        missing.append(("python3-pyudev", exc))

    if missing:
        package_list = [package for package, _ in missing]
        packages = ", ".join(package_list)
        apt_packages = " ".join(package_list)
        details = "; ".join(str(exc) for _, exc in missing)
        raise StartupError(_(
            "Missing Python dependency ({packages}). Install with: sudo apt install {apt_packages}. "
            "Details: {details}"
        ).format(packages=packages, apt_packages=apt_packages, details=details))

    try:
        from ui.gtk import GLib as _GLib, Gtk as _Gtk
        GLib, Gtk = _GLib, _Gtk
    except Exception as exc:
        detail = str(exc)
        if "already loaded" in detail or "Requiring namespace" in detail:
            reason = _(
                "GDK/GTK version conflict: the process already loaded an "
                "incompatible version. FastPad requires GDK 3 and GTK 3. "
                "Make sure the executable uses /usr/bin/python3 and that no "
                "GTK 4 imports are injected by PYTHONPATH/sitecustomize."
            )
        else:
            reason = _(
                "Could not load GTK 3/GDK 3. Install or repair the "
                "packages: sudo apt install python3-gi gir1.2-gtk-3.0."
            )
        raise StartupError(_("{reason} Technical details: {error}").format(reason=reason, error=detail)) from exc

    from launcher.monitor import ControllerLauncher as _ControllerLauncher
    from ui.launcher.window import ControllerDialog as _ControllerDialog
    ControllerDialog, ControllerLauncher = _ControllerDialog, _ControllerLauncher


def open_launcher_once(device_path=None, input_mode_name=None):
    """Open one controller picker for an already-connected device."""
    candidates = [device_path] if device_path else []
    if evdev is None:
        raise StartupError(_("The evdev module is not available to find the controller."))
    try:
        available_devices = list(evdev.list_devices())
    except Exception as exc:
        available_devices = []
        LOG.warning("Could not list devices to open the Launcher: %s", exc)
    candidates.extend(available_devices)
    selected = None
    selected_name = "Controle"
    selected_uniq = ""
    attempted = set()
    for candidate in candidates:
        if candidate in attempted:
            continue
        attempted.add(candidate)
        try:
            device = evdev.InputDevice(candidate)
            try:
                if is_gamepad(device):
                    selected = candidate
                    selected_name, selected_uniq = device.name, device_uniq(device)
                    break
            finally:
                device.close()
        except (OSError, PermissionError):
            continue
    config = STORE.load()
    if selected is None:
        # Sem controle conectado (ou sem permissão): o Launcher abre mesmo assim, por teclado/mouse
        # (como na tecla global). Antes abortava e o configurador só mostrava "não foi possível abrir".
        LOG.info("No accessible controller: opening the Launcher in keyboard/mouse mode")
        selected_name = "teclado/mouse"
    else:
        properties = {}
        try:
            properties = udev_properties(selected)
        except Exception:
            LOG.debug("Could not read the udev properties of %s", selected, exc_info=True)
        config["_active_device_fingerprint"] = controller_fingerprint(
            properties, selected_name, selected, selected_uniq)
    prompt_lock_fd = acquire_prompt_lock()
    if prompt_lock_fd is None:
        if input_mode_name is None and instance.raise_open_screen():        # pedido pelo menu, não pelo configurador
            LOG.info("A FastPad window is already open; bringing it to the front")
            return 0
        LOG.info("The Launcher is already open; explicit request ignored")
        return instance.EXIT_LAUNCHER_ALREADY_OPEN
    try:
        prompt = ControllerDialog(
            selected, config, on_closed=lambda _dialog: Gtk.main_quit(),
            prompt_lock_fd=prompt_lock_fd, initial_input_mode=input_mode_name,
            from_settings=input_mode_name is not None,       # só o configurador passa o modo de entrada
        )
    except Exception:
        release_prompt_lock(prompt_lock_fd)
        raise
    LOG.info("Opening the Launcher explicitly for %s (%s)", selected_name, selected)
    prompt.show()

    def on_shortcut():
        prompt.toggle_by_shortcut()
        return GLib.SOURCE_CONTINUE
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, TOGGLE_SIGNAL, on_shortcut)

    def on_raise():
        prompt.bring_back()
        return GLib.SOURCE_CONTINUE
    GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, RAISE_SIGNAL, on_raise)
    announce(prompt_lock_fd)
    Gtk.main()
    PLAYER.drain()          # a janela e a trava já se foram; o processo só espera o último som
    return 0


def configure_logging(debug=False, log_file=None):
    """Log to terminal/journal and a rotating file; never hide stderr if disk fails."""
    log_path = Path(log_file).expanduser() if log_file else paths.log_dir() / "fastpad.log"
    error = logging_setup.configure_logging(
        log_path, debug=debug, max_bytes=2 * 1024 * 1024, backup_count=4)
    if error is None:
        LOG.info("Diagnostic file: %s", log_path)
    else:
        LOG.warning(
            "Could not create the log file at %s: %s. "
            "The records will go on in the terminal/journal.", log_path, error
        )
    LOG.info("FastPad %s started; level=%s", APP_VERSION, "DEBUG" if debug else "INFO")


def configured_language():
    """O idioma escolhido nas configurações. Lido por um store próprio, antes do log: o aviso de configuração
    corrompida precisa se repetir na leitura do STORE, quando o arquivo de log já existe."""
    return ConfigStore().load()["language"]


def main():
    migration = migrate_legacy_folder()      # antes de qualquer leitura: a pasta de dados de antes do nome FastPad
    # O idioma das configurações vale antes da ajuda e antes de importar as telas (initialize_runtime_dependencies):
    # os textos fixos delas são traduzidos na importação.
    i18n.set_language(configured_language())
    i18n.translate_argparse()
    parser = argparse.ArgumentParser(
        prog="fastpad-monitor",
        description=_("Monitors controllers and offers the configured applications."),
        epilog=_(
            "Examples: fastpad-monitor --check; "
            "fastpad-monitor --debug; "
            "journalctl --user -u fastpad.service -f"
        ),
    )
    parser.add_argument("--debug", action="store_true", help=_("shows detailed events and error tracebacks"))
    parser.add_argument("--log-file", metavar=_("FILE"), help=_("sets the log file"))
    parser.add_argument("--check", action="store_true",
                        help=_("checks dependencies, GTK/GDK, udev, controllers and configuration without opening the window"))
    parser.add_argument("--open-launcher", action="store_true", help=_("opens the picker now for an already connected controller"))
    parser.add_argument("--device", help=_("controller event device to use with --open-launcher"))
    parser.add_argument("--input-mode", choices=("keyboard", "gamepad"),
                        help=_("initial input mode of the hints (inherited from whoever opened the Launcher)"))
    parser.add_argument("--version", action="version", version=f"%(prog)s {APP_VERSION}")
    args = parser.parse_args()

    # Keep a console logger active while reading configuration. Once the user
    # preference is known, configure the rotating file handler exactly once.
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
        force=True,
    )
    try:
        config = STORE.load()
        env_debug = os.environ.get("FASTPAD_LOGLEVEL", "").strip().upper() == "DEBUG"
        debug = bool(args.debug or config["debug_logging"] or env_debug)
        configure_logging(debug=debug, log_file=args.log_file)
        if migration:
            LOG.log(*migration)
        initialize_runtime_dependencies()

        if args.check:
            from diagnostics import run_diagnostics
            return run_diagnostics()

        if not (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")):
            raise StartupError(_(
                "No graphical session was found (DISPLAY/WAYLAND_DISPLAY missing). "
                "Start FastPad from the Cinnamon session or check "
                "the environment of the systemd --user service."
            ))
        # Sem a tela o GTK não reclama, e o monitor ficaria vivo sem conseguir abrir nada: acontece quando o systemd o
        # religa entre duas sessões, com a credencial da que terminou.
        from ui.gtk import Gdk
        if Gdk.Display.get_default() is None:
            raise StartupError(_("Could not open the X11 display."))

        try:
            signal.signal(signal.SIGTERM, lambda *_: Gtk.main_quit() if Gtk.main_level() else None)
        except Exception:
            LOG.debug("Could not register the SIGTERM handler", exc_info=True)

        if args.open_launcher:
            return open_launcher_once(args.device, args.input_mode)

        LOG.info("Starting the udev monitor; DISPLAY=%s WAYLAND_DISPLAY=%s", os.environ.get("DISPLAY"), os.environ.get("WAYLAND_DISPLAY"))
        launcher = ControllerLauncher()
        launcher.run()
        return 0
    except StartupError as exc:
        LOG.error("Startup interrupted: %s", exc)
        print("\n" + _("ERROR: {error}").format(error=exc), file=sys.stderr)
        print(_("Diagnostics: fastpad-monitor --check"), file=sys.stderr)
        print("Log: ~/.local/state/fastpad/fastpad.log", file=sys.stderr)
        if args.debug:
            traceback.print_exc()
        return 1
    except KeyboardInterrupt:
        LOG.info("Run interrupted by the user")
        return 130
    except PermissionError as exc:
        LOG.exception("Insufficient permission during startup")
        print("\n" + _(
            "PERMISSION ERROR: {error}. Check the permissions of ~/.config/fastpad, "
            "~/.local/state/fastpad and /dev/input/event*. Do not run the monitor with sudo."
        ).format(error=exc), file=sys.stderr)
        print("Log: ~/.local/state/fastpad/fastpad.log", file=sys.stderr)
        if args.debug:
            traceback.print_exc()
        return 1
    except OSError as exc:
        LOG.exception("Operating system error during startup")
        print("\n" + _("SYSTEM ERROR: {error}. Check paths, permissions and input devices.").format(error=exc),
              file=sys.stderr)
        print(_("Run fastpad-monitor --check for diagnostics."), file=sys.stderr)
        print("Log: ~/.local/state/fastpad/fastpad.log", file=sys.stderr)
        if args.debug:
            traceback.print_exc()
        return 1
    except Exception as exc:
        LOG.exception("Unexpected error while starting FastPad: %s", exc)
        print("\n" + _("UNEXPECTED ERROR: {error}").format(error=exc), file=sys.stderr)
        print(_("Run fastpad-monitor --check for diagnostics."), file=sys.stderr)
        print(_("See: {path}").format(path="~/.local/state/fastpad/fastpad.log"), file=sys.stderr)
        print(_("Run again with --debug to get the full traceback."), file=sys.stderr)
        if args.debug:
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
