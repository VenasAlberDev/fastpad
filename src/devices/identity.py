"""Identidade dos controles: o que é um controle e qual identificador estável ele tem.

Única regra para o monitor, o Launcher e o configurador. O identificador é a chave dos perfis de botões
(`button_mappings`), da abertura automática e do catálogo: mudar o resultado de `controller_fingerprint`
para um mesmo controle faz o usuário perder essas associações.

- Bluetooth (`ID_BUS=bluetooth`) com `uniq`: `bluetooth:<endereço do controle>` (1.0.0). O `ID_PATH` de um
  controle Bluetooth é o do adaptador: todos teriam a mesma identidade.
- Dongles da 8BitDo (`ID_VENDOR_ID=2dc8`): `device:<vid>:<pid>:<nome>`, sem serial nem porta (1.0.0). O dongle às
  vezes informa outro serial e passa de uma porta a outra; dois dongles iguais viram um registro só.
- Com `ID_SERIAL_SHORT`: identifica o aparelho físico (dois controles iguais com serial diferente viram
  registros distintos).
- Sem serial, usa `ID_PATH`, que depende da porta USB: o mesmo controle em outra porta vira outro registro, e
  dois controles idênticos na mesma porta (em momentos distintos) viram o mesmo registro.
- Sem serial nem `ID_PATH`, cai em `device:<vid>:<pid>:<nome>`: controles idênticos são indistinguíveis. O nome é o
  do evdev; sem ele a identidade dependeria do número do nó `eventN`.

`legacy_fingerprint` é a regra de antes da 1.0.0: o monitor a usa para levar os dados gravados com ela para a
identidade nova (`launcher/monitor.py`).
"""
from __future__ import annotations

import os
from pathlib import Path

from .catalog import fingerprint_detail

SYS_CLASS_INPUT = Path("/sys/class/input")

try:
    import evdev
    from evdev import ecodes
except Exception:
    evdev = None
    ecodes = None

try:
    import pyudev
except Exception:
    pyudev = None


def usable_serial(value) -> str:
    """Número de série utilizável do udev; "" quando ausente ou o marcador "noserial" (0.13.0).

    Aparelhos sem serial (ex.: dispositivos virtuais) informam "noserial": usá-lo juntaria todos no mesmo
    registro, e remover um removeria o grupo.
    """
    text = str(value or "").strip()
    return "" if text.lower() == "noserial" else text


# Fabricantes cujo receptor (dongle) não tem serial nem porta confiáveis: identidade pelo modelo.
MODEL_IDENTITY_VENDORS = frozenset({"2dc8"})


def controller_fingerprint(properties, device_name="", devnode="", uniq="") -> str:
    """Identificador estável do controle físico, a partir das propriedades udev e do nome e `uniq` do evdev."""
    properties = properties or {}
    address = str(uniq or "").strip().lower()
    if address and str(properties.get("ID_BUS") or "").strip() == "bluetooth":
        return f"bluetooth:{address}"
    if str(properties.get("ID_VENDOR_ID") or "").strip().lower() in MODEL_IDENTITY_VENDORS:
        return _model_fingerprint(properties, device_name, devnode)
    return legacy_fingerprint(properties, device_name, devnode)


def legacy_fingerprint(properties, device_name="", devnode="") -> str:
    """Identificador pela regra de antes da 1.0.0 (serial, porta, modelo), o que os dados antigos guardam."""
    properties = properties or {}
    serial_short = usable_serial(properties.get("ID_SERIAL_SHORT"))
    path = str(properties.get("ID_PATH") or "").strip()
    serial = usable_serial(properties.get("ID_SERIAL"))
    if serial_short:
        return f"serial:{serial_short}"
    if path:
        return f"path:{path}"
    if serial:
        return f"serial:{serial}"
    return _model_fingerprint(properties, device_name, devnode)


def _model_fingerprint(properties, device_name, devnode) -> str:
    vendor = str(properties.get("ID_VENDOR_ID") or properties.get("ID_VENDOR") or "unknown").strip()
    product = str(properties.get("ID_MODEL_ID") or properties.get("ID_MODEL") or "unknown").strip()
    name = str(device_name or properties.get("NAME") or Path(devnode or "input").name).strip()
    return f"device:{vendor}:{product}:{name}"


def device_uniq(device) -> str:
    """`uniq` do dispositivo evdev (no Bluetooth, o endereço do controle); "" sem ele."""
    return str(getattr(device, "uniq", "") or "")


def is_gamepad(device) -> bool:
    """O dispositivo evdev tem botões de controle (BTN_SOUTH) ou de joystick (BTN_TRIGGER)."""
    try:
        keys = set(device.capabilities().get(ecodes.EV_KEY, []))
    except OSError:
        return False
    return bool(keys & {ecodes.BTN_SOUTH, ecodes.BTN_TRIGGER})


def input_driver(devnode, sys_root=SYS_CLASS_INPUT) -> str:
    """Driver do kernel do controle em `devnode` ("xpad", "playstation"...); "" se não der para saber."""
    try:
        link = Path(sys_root) / Path(str(devnode)).name / "device" / "device" / "driver"
        return os.path.basename(os.path.realpath(link)) if link.is_symlink() else ""
    except (OSError, ValueError):
        return ""


def udev_properties(devnode, context=None) -> dict:
    """Propriedades udev de um nó `/dev/input/event*`; levanta a exceção do pyudev se não der para ler."""
    context = context if context is not None else pyudev.Context()
    return dict(pyudev.Devices.from_device_file(context, devnode).properties)


def fingerprint_for_path(devnode) -> str:
    """Identidade do controle em `devnode`; "" quando não há controle ou ele não pode ser lido."""
    if not devnode or pyudev is None or evdev is None:
        return ""
    try:
        properties = udev_properties(devnode)
        device = evdev.InputDevice(devnode)
        try:
            name, uniq = device.name, device_uniq(device)
        finally:
            device.close()
        return controller_fingerprint(properties, name, devnode, uniq)
    except Exception:
        return ""


def scan_connected_gamepads() -> list[dict]:
    """Controles conectados, um registro por identidade: `id`, `name`, `detail` e `nodes`."""
    if evdev is None or pyudev is None:
        return []
    found = {}
    try:
        context = pyudev.Context()
        devices = context.list_devices(subsystem="input")
    except Exception:
        return []
    for item in devices:
        devnode = item.device_node
        properties = dict(item.properties)
        if not devnode or not devnode.startswith("/dev/input/event"):
            continue
        if properties.get("ID_INPUT_JOYSTICK") != "1":
            continue
        try:
            device = evdev.InputDevice(devnode)
            try:
                valid = is_gamepad(device)
                name, uniq = device.name, device_uniq(device)
            finally:
                device.close()
        except OSError:
            continue
        if not valid:
            continue
        fingerprint = controller_fingerprint(properties, name, devnode, uniq)
        label = name or properties.get("ID_MODEL_FROM_DATABASE") or "Controle"
        entry = found.setdefault(fingerprint, {
            "id": fingerprint, "name": label, "detail": fingerprint_detail(fingerprint), "nodes": []})
        entry["nodes"].append(devnode)
    return sorted(found.values(), key=lambda item: item["name"].casefold())


def find_gamepad(explicit_path=None):
    """Nó do controle pedido ou do primeiro controle legível; None quando não há."""
    if evdev is None:
        return None
    if explicit_path:
        return explicit_path
    for path in evdev.list_devices():
        try:
            device = evdev.InputDevice(path)
            valid = is_gamepad(device)
            device.close()
            if valid:
                return path
        except OSError:
            continue
    return None
