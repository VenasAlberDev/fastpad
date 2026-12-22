"""Regras puras de domínio do Bluetooth: modelos imutáveis, classificação, filtros e bateria (1.1.0).

Camada 1 ("pure" em `tests/system/test_dependency_rules.py`): sem GTK/`gi`, `dbus`, `evdev`,
`pyudev`, `subprocess` nem leitura/escrita de arquivos. Qualquer interface (a janela provisória
desta versão ou o futuro Hub com Áudio e indicador de Controles/Bateria) consome apenas estes
modelos e funções.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Literal

DeviceKind = Literal["gamepad", "audio", "keyboard", "mouse", "other"]
DeviceFilter = Literal["peripherals", "gamepads", "audio", "all_named", "all"]
BusyAction = Literal["pairing", "connecting", "disconnecting", "removing"]
PairingMode = Literal["display_only", "confirm", "input_secret"]
SecretKind = Literal["pin", "passkey"]
BatterySource = Literal["sysfs", "bluez"]
ErrorCode = Literal[
    "NO_ADAPTER",
    "SERVICE_UNAVAILABLE",
    "ADAPTER_OFF",
    "RFKILL_HARD_BLOCKED",
    "PERMISSION_DENIED",
    "AUTH_FAILED",
    "TIMEOUT",
    "BUSY",
    "SSP_NOT_RESTORED",
    "FAILED",
]

DEVICE_FILTERS: tuple[DeviceFilter, ...] = ("peripherals", "gamepads", "audio", "all_named", "all")

_MAC_RE = re.compile(r"^[0-9A-Fa-f]{2}(?:[:_-][0-9A-Fa-f]{2}){5}$")
_MAC_FIND_RE = re.compile(r"(?<![0-9A-Fa-f])([0-9A-Fa-f]{2}(?:[:_-][0-9A-Fa-f]{2}){5})(?![0-9A-Fa-f])")
_BT_BASE_UUID_SUFFIX = "-0000-1000-8000-00805f9b34fb"

# UUIDs de 16 bits que identificam fones, caixas de som e receptores de áudio (não inclui Audio
# Source 110a nem Audio Gateway 1112/111f sozinhos, que telefones e PCs anunciam).
AUDIO_DEVICE_UUIDS: frozenset[str] = frozenset({
    "110b",  # A2DP Audio Sink
    "110d",  # Advanced Audio Distribution Profile (A2DP)
    "1108",  # HSP Headset
    "111e",  # HFP Hands-Free unit
    "184e",  # LE Audio Stream Control
    "184f",  # LE Audio Broadcast Audio Scan
    "1850",  # LE Audio Published Audio Capabilities
    "1853",  # LE Audio Common Audio
    "1854",  # LE Audio Hearing Access
    "1855",  # LE Audio Telephony and Media Audio
})

HID_DEVICE_UUIDS: frozenset[str] = frozenset({
    "1124",  # Classic Bluetooth HID
    "1812",  # BLE HID over GATT (HOGP)
})

# Lista branca para `org.bluez.Agent1.AuthorizeService`: apenas perfis de entrada, bateria e áudio.
# Nunca inclui transferência de arquivos (OBEX OPP 1105 / FTP 1106), rede (PAN 1115..1117, DUN 1103),
# agenda/mensagens (PBAP 112f, MAP 1132) ou porta serial arbitrária (SPP 1101).
SAFE_SERVICE_UUIDS: frozenset[str] = frozenset({
    "1124",  # HID
    "1812",  # HOGP
    "1200",  # PnP Information
    "1800",  # Generic Access
    "1801",  # Generic Attribute
    "180a",  # Device Information
    "180f",  # Battery Service
    "110a",  # A2DP Audio Source
    "110b",  # A2DP Audio Sink
    "110d",  # A2DP Profile
    "110c",  # AVRCP Target
    "110e",  # AVRCP Remote Control
    "110f",  # AVRCP Controller
    "1108",  # HSP Headset
    "1112",  # HSP Audio Gateway
    "111e",  # HFP Hands-Free
    "184e",  # LE Audio Stream Control
    "184f",  # LE Audio Broadcast Audio Scan
    "1850",  # LE Audio Published Audio Capabilities
    "1853",  # LE Audio Common Audio
    "1854",  # LE Audio Hearing Access
    "1855",  # LE Audio TMAS
})

# Major Class 0x04 (Audio/Video): minors de dispositivos de áudio (exclui TV/câmera/monitor).
_AUDIO_VIDEO_MINORS: frozenset[int] = frozenset({
    0x00,  # Uncategorized Audio/Video
    0x01,  # Wearable Headset
    0x02,  # Hands-free
    0x04,  # Microphone
    0x05,  # Loudspeaker
    0x06,  # Headphones
    0x07,  # Portable Audio
    0x08,  # Car Audio
    0x0A,  # HiFi Audio
})

_NON_PERIPHERAL_MAJOR_CLASSES: frozenset[int] = frozenset({
    0x01,  # Computer
    0x02,  # Phone
    0x03,  # LAN / Network Access Point
    0x06,  # Imaging (impressora, scanner, câmera)
})

_NON_PERIPHERAL_ICON_PREFIXES: tuple[str, ...] = (
    "phone",
    "computer",
    "printer",
    "scanner",
    "network",
    "modem",
    "camera",
    "video-display",
)

_KIND_ORDER: dict[DeviceKind, int] = {
    "gamepad": 0,
    "audio": 1,
    "keyboard": 2,
    "mouse": 3,
    "other": 4,
}


@dataclass(frozen=True)
class BatteryInfo:
    percent: int
    charging: bool | None = None
    source: BatterySource = "bluez"


@dataclass(frozen=True)
class AdapterSnapshot:
    path: str
    address: str
    name: str
    powered: bool
    discovering: bool
    rfkill_soft_blocked: bool = False
    rfkill_hard_blocked: bool = False


@dataclass(frozen=True)
class BluetoothDevice:
    path: str
    address: str
    name: str
    has_real_name: bool
    kind: DeviceKind
    paired: bool
    trusted: bool
    connected: bool
    rssi: int | None = None
    icon: str = ""
    battery: BatteryInfo | None = None
    busy_action: BusyAction | None = None
    fastpad_id: str | None = None


@dataclass(frozen=True)
class PairingRequest:
    request_id: int
    device_path: str
    address: str
    device_name: str
    mode: PairingMode
    secret_kind: SecretKind | None = None
    code: str = ""
    entered: int = 0


@dataclass(frozen=True)
class BluetoothError:
    code: ErrorCode
    detail: str = ""
    address: str = ""
    operation: str = ""


@dataclass(frozen=True)
class BtmgmtAdapterInfo:
    index: int
    name: str
    address: str
    supported_settings: frozenset[str] = frozenset()
    current_settings: frozenset[str] = frozenset()

    @property
    def powered(self) -> bool:
        return "powered" in self.current_settings

    @property
    def ssp_supported(self) -> bool:
        return "ssp" in self.supported_settings

    @property
    def ssp_enabled(self) -> bool:
        return "ssp" in self.current_settings

    @property
    def sc_supported(self) -> bool:
        return "secure-conn" in self.supported_settings

    @property
    def sc_enabled(self) -> bool:
        return "secure-conn" in self.current_settings


@dataclass(frozen=True)
class BluetoothSnapshot:
    available: bool
    adapter: AdapterSnapshot | None = None
    devices: tuple[BluetoothDevice, ...] = ()
    pairing_request: PairingRequest | None = None
    last_error: BluetoothError | None = None
    unavailable_code: ErrorCode | None = None
    ssp_workaround_enabled: bool = False
    ssp_workaround_busy: bool = False
    power_busy: bool = False


def normalize_address(address: str | None) -> str:
    """Normaliza um endereço MAC para `AA:BB:CC:DD:EE:FF`; `""` quando inválido."""
    text = str(address or "").strip()
    if not _MAC_RE.match(text):
        return ""
    octets = re.split(r"[:_-]", text)
    return ":".join(part.upper() for part in octets)


def extract_address(text: str | None) -> str:
    """Extrai e normaliza o primeiro endereço MAC de 6 octetos contido em `text`; `""` se não houver."""
    match = _MAC_FIND_RE.search(str(text or ""))
    return normalize_address(match.group(1)) if match else ""


def fastpad_device_id(address: str | None, kind: DeviceKind) -> str | None:
    """Identidade `bluetooth:<mac minúsculo>` compatível com `devices/identity.py` para controles."""
    if kind != "gamepad":
        return None
    normalized = normalize_address(address)
    return f"bluetooth:{normalized.lower()}" if normalized else None


def is_bare_mac_name(value: str | None) -> bool:
    """True se o texto é vazio ou apenas um endereço MAC (`AA:BB:...` ou `AA-BB-...`)."""
    text = str(value or "").strip()
    return not text or bool(_MAC_RE.match(text))


def has_real_name(name: str | None, alias: str | None = None, address: str | None = None) -> bool:
    """True quando `Name` ou `Alias` traz um nome humano diferente do próprio endereço MAC."""
    addr_norm = normalize_address(address)
    for candidate in (alias, name):
        text = str(candidate or "").strip()
        if not text or is_bare_mac_name(text):
            continue
        if addr_norm and normalize_address(text) == addr_norm:
            continue
        return True
    return False


def display_name(name: str | None, alias: str | None = None, address: str | None = None) -> str:
    """Nome amigável para exibição: `Alias` real, senão `Name` real, senão o MAC normalizado."""
    addr_norm = normalize_address(address)
    for candidate in (alias, name):
        text = str(candidate or "").strip()
        if text and not is_bare_mac_name(text):
            if not (addr_norm and normalize_address(text) == addr_norm):
                return text
    if addr_norm:
        return addr_norm
    return str(alias or name or address or "").strip()


def short_uuid(uuid_str: str | None) -> str:
    """Reduz um UUID Bluetooth padrão (128/32/16 bits) ao código hexadecimal curto minúsculo."""
    text = str(uuid_str or "").strip().lower()
    if not text:
        return ""
    if text.startswith("0x"):
        text = text[2:]
    if text.endswith(_BT_BASE_UUID_SUFFIX):
        prefix = text[: -len(_BT_BASE_UUID_SUFFIX)]
        if len(prefix) == 8 and all(ch in "0123456789abcdef" for ch in prefix):
            return prefix[4:] if prefix.startswith("0000") else prefix
    if len(text) == 8 and text.startswith("0000") and all(ch in "0123456789abcdef" for ch in text):
        return text[4:]
    if len(text) == 4 and all(ch in "0123456789abcdef" for ch in text):
        return text
    return text


def is_safe_service_uuid(uuid_str: str | None) -> bool:
    """True se o perfil está na lista branca de entrada/bateria/áudio do `AuthorizeService`."""
    return short_uuid(uuid_str) in SAFE_SERVICE_UUIDS


def can_auto_authorize_service(
    uuid_str: str | None, *, trusted: bool = False, user_initiated: bool = False
) -> bool:
    """Política do `Agent1.AuthorizeService`: só dispositivo confiável/acionado e perfil seguro."""
    return (trusted or user_initiated) and is_safe_service_uuid(uuid_str)


def _classify_by_icon(icon: str) -> DeviceKind | None:
    clean = icon.strip().lower()
    if not clean:
        return None
    if clean in ("input-gaming", "input-joystick"):
        return "gamepad"
    if clean == "input-keyboard":
        return "keyboard"
    if clean in ("input-mouse", "input-touchpad", "input-tablet"):
        return "mouse"
    if clean.startswith("audio-") or clean == "multimedia-player":
        return "audio"
    if clean.startswith(_NON_PERIPHERAL_ICON_PREFIXES):
        return "other"
    return None


def _classify_by_class(device_class: int | None) -> DeviceKind | None:
    if device_class is None or isinstance(device_class, bool) or not isinstance(device_class, int) or device_class <= 0:
        return None
    major = (device_class >> 8) & 0x1F
    if major == 0x05:  # Peripheral (HID)
        sub_minor = (device_class >> 2) & 0x0F
        if sub_minor in (0x01, 0x02):  # Joystick, Gamepad
            return "gamepad"
        role = (device_class >> 6) & 0x03
        if role in (0x01, 0x03):  # Keyboard ou Combo teclado/apontador
            return "keyboard"
        if role == 0x02:  # Pointing device
            return "mouse"
    if major == 0x04:  # Audio/Video
        minor = (device_class >> 2) & 0x3F
        if minor in _AUDIO_VIDEO_MINORS:
            return "audio"
    if major in _NON_PERIPHERAL_MAJOR_CLASSES:
        return "other"
    return None


def _classify_by_appearance(appearance: int | None) -> DeviceKind | None:
    if appearance is None or isinstance(appearance, bool) or not isinstance(appearance, int) or appearance <= 0:
        return None
    if appearance in (0x03C3, 0x03C4) or (0x0A40 <= appearance <= 0x0A4F):
        return "gamepad"
    if appearance == 0x03C1:
        return "keyboard"
    if appearance == 0x03C2:
        return "mouse"
    if (0x0840 <= appearance <= 0x08BF) or (0x0940 <= appearance <= 0x097F):
        return "audio"
    return None


def _classify_hid_by_name(name: str) -> DeviceKind:
    lowered = name.strip().casefold()
    if any(word in lowered for word in ("mouse", "trackpad", "touchpad")):
        return "mouse"
    if "keyboard" in lowered or "teclado" in lowered:
        return "keyboard"
    return "gamepad"


def classify_device(
    *,
    icon: str = "",
    device_class: int | None = None,
    appearance: int | None = None,
    uuids: Iterable[str] = (),
    name: str = "",
) -> DeviceKind:
    """Classifica um dispositivo Bluetooth combinando `Icon`, `Class`, `Appearance` e `UUIDs`."""
    by_class = _classify_by_class(device_class)
    by_appearance = _classify_by_appearance(appearance)
    by_icon = _classify_by_icon(icon)

    for resolved in (by_icon, by_class, by_appearance):
        if resolved in ("gamepad", "keyboard", "mouse", "audio"):
            return resolved
    if "other" in (by_icon, by_class):
        return "other"

    short_uuids = {short_uuid(item) for item in (uuids or ()) if item}
    if short_uuids & HID_DEVICE_UUIDS:
        return _classify_hid_by_name(name)
    if short_uuids & AUDIO_DEVICE_UUIDS:
        return "audio"
    return "other"


def make_battery_info(
    percent: int | None, charging: bool | None = None, source: BatterySource = "bluez"
) -> BatteryInfo | None:
    """Cria `BatteryInfo` apenas para inteiros válidos em `0..100` (nunca `bool` nem fora de faixa)."""
    if percent is None or isinstance(percent, bool) or not isinstance(percent, int):
        return None
    if not (0 <= percent <= 100):
        return None
    clean_charging = charging if isinstance(charging, bool) else None
    return BatteryInfo(percent=percent, charging=clean_charging, source=source)


def merge_battery(
    sysfs_battery: BatteryInfo | None, bluez_percent: int | None, *, connected: bool = True
) -> BatteryInfo | None:
    """Combina a leitura do sysfs (`power_supply`, com `charging`) e a do `org.bluez.Battery1`.

    Quando desconectado ou sem leitura válida em nenhuma fonte, devolve `None` (nunca `0%` falso).
    """
    if not connected:
        return None
    if sysfs_battery is not None:
        valid_sysfs = make_battery_info(sysfs_battery.percent, sysfs_battery.charging, "sysfs")
        if valid_sysfs is not None:
            return valid_sysfs
    return make_battery_info(bluez_percent, None, "bluez")


def build_device(
    *,
    path: str,
    address: str,
    name: str | None = None,
    alias: str | None = None,
    icon: str = "",
    device_class: int | None = None,
    appearance: int | None = None,
    uuids: Iterable[str] = (),
    paired: bool = False,
    trusted: bool = False,
    connected: bool = False,
    rssi: int | None = None,
    sysfs_battery: BatteryInfo | None = None,
    bluez_battery_percent: int | None = None,
    busy_action: BusyAction | None = None,
) -> BluetoothDevice:
    """Constrói um `BluetoothDevice` consistente a partir das propriedades do BlueZ e do sysfs."""
    norm_addr = normalize_address(address) or str(address or "").strip()
    real_name = has_real_name(name, alias, norm_addr)
    shown_name = display_name(name, alias, norm_addr)
    kind = classify_device(
        icon=icon,
        device_class=device_class,
        appearance=appearance,
        uuids=uuids,
        name=shown_name if real_name else "",
    )
    clean_rssi = int(rssi) if (rssi is not None and not isinstance(rssi, bool) and isinstance(rssi, int)) else None
    battery = merge_battery(sysfs_battery, bluez_battery_percent, connected=bool(connected))
    return BluetoothDevice(
        path=str(path),
        address=norm_addr,
        name=shown_name,
        has_real_name=real_name,
        kind=kind,
        paired=bool(paired),
        trusted=bool(trusted),
        connected=bool(connected),
        rssi=clean_rssi,
        icon=str(icon or ""),
        battery=battery,
        busy_action=busy_action,
        fastpad_id=fastpad_device_id(norm_addr, kind),
    )


def _device_sort_key(device: BluetoothDevice) -> tuple:
    connection_rank = 0 if device.connected else (1 if device.paired else 2)
    kind_rank = _KIND_ORDER.get(device.kind, 4)
    rssi_missing = 0 if device.rssi is not None else 1
    rssi_rank = -(device.rssi if device.rssi is not None else -999)
    name_missing = 0 if device.has_real_name else 1
    return (
        connection_rank,
        kind_rank,
        name_missing,
        rssi_missing,
        rssi_rank,
        device.name.casefold(),
        device.address,
    )


def sort_devices(devices: Iterable[BluetoothDevice]) -> tuple[BluetoothDevice, ...]:
    """Ordena dispositivos: conectados → pareados → controles → áudio → entrada → outros → RSSI → nome."""
    return tuple(sorted(devices, key=_device_sort_key))


def filter_devices(
    devices: Iterable[BluetoothDevice], mode: DeviceFilter = "peripherals"
) -> tuple[BluetoothDevice, ...]:
    """Filtra e ordena os dispositivos conforme o modo selecionado pela interface."""
    ordered = sort_devices(devices)
    if mode == "all":
        return ordered
    if mode == "gamepads":
        return tuple(d for d in ordered if d.kind == "gamepad")
    if mode == "audio":
        return tuple(d for d in ordered if d.kind == "audio")
    if mode == "all_named":
        return tuple(d for d in ordered if d.has_real_name)
    # "peripherals" (padrão): periféricos de jogo/áudio/entrada + qualquer dispositivo já pareado/conectado
    return tuple(
        d for d in ordered
        if d.kind in ("gamepad", "audio", "keyboard", "mouse") or d.paired or d.connected
    )


_HCI_HEADER_RE = re.compile(r"^hci(\d+):\s*(.*)$")


def adapter_index_from_path(adapter_path: str | None) -> int | None:
    """Extrai o índice inteiro `N` de `/org/bluez/hciN` ou `hciN`; `None` quando inválido."""
    tail = str(adapter_path or "").strip().rsplit("/", 1)[-1].lower()
    if tail.startswith("hci") and tail[3:].isdigit():
        return int(tail[3:])
    return None


def parse_btmgmt_info(output: str | None) -> tuple[BtmgmtAdapterInfo, ...]:
    """Interpreta a saída de `btmgmt info` (sem precisar de root) por adaptador `hciN`."""
    entries: dict[int, dict[str, object]] = {}
    current_idx: int | None = None
    current_section = ""

    for raw_line in str(output or "").splitlines():
        if not raw_line.strip():
            continue
        if not raw_line[0].isspace():
            match = _HCI_HEADER_RE.match(raw_line.strip())
            if match:
                current_idx = int(match.group(1))
                current_section = match.group(2).strip().lower()
                entries.setdefault(
                    current_idx,
                    {
                        "name": f"hci{current_idx}",
                        "address": "",
                        "supported": frozenset(),
                        "current": frozenset(),
                    },
                )
            else:
                current_idx = None
                current_section = ""
            continue

        if current_idx is None or "configuration" in current_section:
            continue
        line = raw_line.strip()
        item = entries[current_idx]
        if line.startswith("addr "):
            parts = line.split()
            if len(parts) >= 2:
                item["address"] = normalize_address(parts[1])
        elif line.startswith("supported settings:"):
            tokens = line.partition(":")[2].strip().split()
            item["supported"] = frozenset(tokens)
        elif line.startswith("current settings:"):
            tokens = line.partition(":")[2].strip().split()
            item["current"] = frozenset(tokens)

    return tuple(
        BtmgmtAdapterInfo(
            index=idx,
            name=str(data["name"]),
            address=str(data["address"]),
            supported_settings=data["supported"],  # type: ignore[arg-type]
            current_settings=data["current"],      # type: ignore[arg-type]
        )
        for idx, data in sorted(entries.items())
    )


def classify_dbus_error(
    error_name: str | None,
    message: str = "",
    *,
    adapter_powered: bool = True,
    rfkill_hard_blocked: bool = False,
) -> ErrorCode:
    """Traduz nomes/mensagens de exceções D-Bus/BlueZ para um `ErrorCode` semântico."""
    if rfkill_hard_blocked:
        return "RFKILL_HARD_BLOCKED"
    name = str(error_name or "").strip()
    msg = "-".join(str(message or "").lower().split())
    if name in (
        "org.freedesktop.DBus.Error.ServiceUnknown",
        "org.freedesktop.DBus.Error.NameHasNoOwner",
        "org.freedesktop.DBus.Error.Spawn.ServiceNotFound",
    ):
        return "SERVICE_UNAVAILABLE"
    if not adapter_powered or "not-powered" in msg or "adapter-off" in msg:
        return "ADAPTER_OFF"
    if name in (
        "org.bluez.Error.AuthenticationFailed",
        "org.bluez.Error.AuthenticationRejected",
        "org.bluez.Error.AuthenticationCanceled",
        "org.bluez.Error.ConnectionAttemptFailed",
    ) and ("auth" in name.lower() or "pin" in msg or "key" in msg or "auth" in msg):
        return "AUTH_FAILED"
    if name in (
        "org.bluez.Error.AuthenticationTimeout",
        "org.freedesktop.DBus.Error.NoReply",
        "org.freedesktop.DBus.Error.TimedOut",
    ) or "timed-out" in msg or "timeout" in msg:
        return "TIMEOUT"
    if name == "org.bluez.Error.InProgress" or "in-progress" in msg or "busy" in msg:
        return "BUSY"
    if name == "org.bluez.Error.DoesNotExist" and "adapter" in msg:
        return "NO_ADAPTER"
    return "FAILED"
