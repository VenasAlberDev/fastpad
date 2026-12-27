"""Os comandos da TV, numa conexão que fica aberta entre um e outro."""
from __future__ import annotations

import threading

from ..tv_contract import NotAuthorized, TvError, TvSession, Unreachable, Volume
from .connection import Connection

SETTINGS_WRITE = "luna://com.webos.settingsservice/setSystemSettings"
HOME = "com.webos.app.home"
# Por estas saídas a TV ignora `setVolume`: quem manda é o outro aparelho.
OTHER_SPEAKERS = {"external_arc", "external_optical", "bt_soundbar", "soundbar", "lineout"}


class Session(TvSession):
    """Abre no primeiro comando e reabre se a conexão caiu entre um e outro. Feche com `close` ou `with`."""

    def __init__(self, tv, connect=Connection):
        self._tv, self._connect = tv, connect
        self._lock = threading.Lock()
        self._connection = None

    def close(self) -> None:
        with self._lock:
            connection, self._connection = self._connection, None
        if connection is not None:
            connection.close()

    def _ask(self, uri: str, payload: dict | None = None) -> dict:
        with self._lock:
            reused = self._connection is not None
            try:
                return self._current().request(uri, payload)
            except Unreachable:
                self._drop()
                if not reused:
                    raise
            try:                             # a conexão parada pode ter caído sem aviso: uma vez de novo
                return self._current().request(uri, payload)
            except Unreachable:
                self._drop()
                raise

    def _current(self):
        if self._connection is None:
            self._connection = self._connect(self._tv)
        return self._connection

    def _drop(self) -> None:
        if self._connection is not None:
            self._connection.close()
            self._connection = None

    # --- entrada
    def switch_input(self, number: int) -> None:
        self._ask("ssap://tv/switchInput", {"inputId": f"HDMI_{number}"})

    def showing_input(self, number: int) -> bool:
        return self.app() == input_app(number)

    def app(self) -> str:
        """O que a TV mostra: um aplicativo dela ou uma entrada."""
        return str(self._ask("ssap://com.webos.applicationManager/getForegroundAppInfo").get("appId") or "")

    def show(self, app: str) -> None:
        """Volta para o que `app()` disse antes."""
        self._ask("ssap://system.launcher/launch", {"id": app})

    def elsewhere(self, number: int) -> str:
        app = self.app() if self.awake() else ""
        return "" if app == input_app(number) else app

    def go_back(self, where: str) -> None:
        self.show(where or HOME)

    def awake(self) -> bool:
        """False: em espera, em que há TVs que ainda respondem pela rede, ou apagando: por uns 4 s ela ainda diz "Active" e a
        entrada certa. As que não dizem contam como ligadas."""
        try:
            answer = self._ask("ssap://com.webos.service.tvpower/power/getPowerState")
            state = f"{answer.get('state') or ''} {answer.get('processing') or ''}"
        except (Unreachable, NotAuthorized):
            raise
        except TvError:
            return True
        return not any(word in state.lower() for word in ("standby", "suspend", "power off"))

    # --- quem ela é
    def macs(self) -> tuple[str, ...]:
        """Os endereços por que ela acorda, o de cabo e o do Wi-Fi."""
        answer = self._ask("ssap://com.webos.service.connectionmanager/getinfo")
        found = [answer.get(each) for each in ("wiredInfo", "wifiInfo")]
        return tuple(str(each.get("macAddress") or "") for each in found if isinstance(each, dict))

    def model(self) -> str:
        return str(self._ask("ssap://system/getSystemInfo").get("modelName") or "")

    # --- luz do painel
    def light(self) -> int:
        settings = self._ask("ssap://settings/getSystemSettings", {"category": "picture", "keys": ["backlight"]}).get("settings")
        return _percent(settings.get("backlight") if isinstance(settings, dict) else None)

    def set_light(self, percent: int) -> None:
        """Não há pedido direto: um aviso invisível, ao fechar, faz a TV mudar. Ela não diz se mudou: `light` confere."""
        change = {"category": "picture", "settings": {"backlight": _limited(percent)}}
        alert = self._ask("ssap://system.notifications/createAlert", {
            "message": " ", "buttons": [{"label": "", "onClick": SETTINGS_WRITE, "params": change}],
            "onclose": {"uri": SETTINGS_WRITE, "params": change}, "onfail": {"uri": SETTINGS_WRITE, "params": change},
        }).get("alertId")
        if not alert:
            raise TvError("the TV did not open the alert that changes the light")
        self._ask("ssap://system.notifications/closeAlert", {"alertId": alert})

    # --- volume
    def volume(self) -> Volume:
        answer = self._ask("ssap://audio/getVolume")
        status = answer.get("volumeStatus") if isinstance(answer.get("volumeStatus"), dict) else answer
        muted = status.get("muteStatus", status.get("muted", status.get("mute")))
        return Volume(_percent(status.get("volume")), muted is True,
                      status.get("adjustVolume") is not False and status.get("soundOutput") not in OTHER_SPEAKERS)

    def set_volume(self, percent: int) -> None:
        self._ask("ssap://audio/setVolume", {"volume": _limited(percent)})

    def set_muted(self, muted: bool) -> None:
        self._ask("ssap://audio/setMute", {"mute": bool(muted)})


def input_app(number: int) -> str:
    """O que `Session.app` diz quando a TV mostra a entrada HDMI `number`."""
    return f"com.webos.app.hdmi{number}"


def _percent(value) -> int:
    """A TV manda número ou texto, conforme a versão."""
    try:
        found = int(value)
    except (TypeError, ValueError):
        raise TvError("the TV did not say the level") from None
    if not 0 <= found <= 100:
        raise TvError("the TV said an impossible level")
    return found


def _limited(percent: int) -> int:
    return max(0, min(100, int(percent)))
