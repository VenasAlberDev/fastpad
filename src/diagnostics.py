"""Diagnóstico de inicialização (`fastpad-monitor --check`)."""
from __future__ import annotations

import logging
import os
import sys

import evdev
import pyudev

from app_info import APP_VERSION
from config.store import STORE
from devices.identity import is_gamepad
from i18n import _
from system.sounds import library_available
from ui.gtk import Gtk

LOG = logging.getLogger("fastpad")


def run_diagnostics():
    """Check dependencies, graphical session and input-device access without opening UI."""
    problems = []
    print(_("FastPad - startup diagnostics"))
    print(_("Version: {version}").format(version=APP_VERSION))
    print(f"Python: {sys.executable} ({sys.version.split()[0]})")

    try:
        if Gtk.get_major_version() != 3:
            problems.append(_("The loaded GTK is not GTK 3 (version {version}).").format(version=Gtk.get_major_version()))
        else:
            print(_("[OK] GTK {version} / GDK 3 loaded.").format(version=Gtk.get_major_version()))
    except Exception as exc:
        problems.append(_("Could not query the GTK version: {error}").format(error=exc))

    display = os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")
    if display:
        print(_("[OK] Graphical session variable found: {display}").format(display=display))
    else:
        print(_("[WARNING] DISPLAY and WAYLAND_DISPLAY are not set. The interface will not be able to open in this "
                "session."))

    try:
        import dbus
        assert dbus.Interface is not None
        print(_("[OK] python3-dbus available (Bluetooth, monitors and power menu)."))
    except Exception:
        print(_("[WARNING] python3-dbus is not installed: the Bluetooth window, the monitors and the power menu will not work."))

    if library_available():
        print(_("[OK] libcanberra available (sounds)."))
    else:
        print(_("[WARNING] libcanberra is not installed: FastPad will work without sounds."))

    try:
        context = pyudev.Context()
        print(_("[OK] udev/netlink access initialized."))
    except Exception as exc:
        problems.append(_("Failed to initialize udev: {error}").format(error=exc))
        context = None

    try:
        devices = evdev.list_devices()
        gamepads = []
        inaccessible = []
        for path in devices:
            try:
                device = evdev.InputDevice(path)
                try:
                    if is_gamepad(device):
                        gamepads.append((path, device.name, os.access(path, os.R_OK)))
                finally:
                    device.close()
            except (OSError, PermissionError) as exc:
                if os.path.basename(path).startswith("event"):
                    inaccessible.append((path, str(exc)))
        if gamepads:
            for path, name, readable in gamepads:
                if readable:
                    print(_("[OK] Accessible controller: {name} ({path})").format(name=name, path=path))
                else:
                    problems.append(_(
                        "Controller detected, but without read permission: {name} ({path}). "
                        "Check the ACL/input group and reconnect the controller."
                    ).format(name=name, path=path))
        else:
            print(_("[WARNING] No accessible gamepad was found now. Connect the controller to test."))
        if inaccessible:
            LOG.debug("Inaccessible event devices: %s", inaccessible)
    except Exception as exc:
        problems.append(_("Failed to list the input devices: {error}").format(error=exc))

    try:
        config = STORE.load()
        print(_("[OK] Configuration loaded: {path}").format(path=STORE.path))
        print(_("[OK] Configured applications: {count}").format(count=len(config.get("applications", []))))
        print(_("[OK] Controllers that open the Launcher on connection: {count}").format(
            count=len(config.get("autolaunch_devices", []))))
    except Exception as exc:
        problems.append(_("Could not read the configuration {path}: {error}").format(path=STORE.path, error=exc))

    if problems:
        print("\n" + _("[FAILURE] The diagnostics found problems:"))
        for item in problems:
            print(f"  - {item}")
        print("\n" + _("See the log: {path}").format(path="~/.local/state/fastpad/fastpad.log"))
        return 1

    print("\n" + _("[OK] Checks completed. Dependencies and basic startup available."))
    print(_("Note: --check does not open the window nor simulate the physical connection of a controller."))
    return 0
