"""TV LG simulada em 127.0.0.1: responde pelo mesmo protocolo da de verdade, sem o TLS. Nada sai deste computador."""
from __future__ import annotations

import json
import socket
import struct
import threading
import time

from modules import lgtv

KEY, CODE = "chave-de-teste", "12345678"
WRITE_URI = "luna://com.webos.settingsservice/setSystemSettings"


class FakeTv:
    """`on=False`: a porta fica fechada. Os defeitos são atributos, mudados pelo teste."""

    def __init__(self, on=True):
        self.key, self.app, self.light, self.volume, self.muted = KEY, "com.webos.app.home", 96, 21, False
        self.sound_output, self.state = "tv_speaker", "Active"
        self.processing = ""                 # o que ela está fazendo, como apagar
        self.silent = False                  # aceita a conexão e não responde
        self.drop_next = 0                   # derruba a conexão nos próximos pedidos
        self.register_errors = 0             # erros passageiros no cadastro, ao acordar
        self.ignored_switches = 0            # trocas de entrada aceitas sem efeito
        self.text_levels = False             # há versões que mandam os níveis como texto
        self.pairing = "PROMPT"              # como ela pergunta a quem não conhece: "PIN" mostra o CODE
        self.unsigned_only = False           # recusa o cadastro assinado
        self.accepts = True                  # no "PROMPT" sem código, a pessoa aceita na TV
        self.asked, self.connections, self.prompts = [], 0, 0
        self._alerts, self._server, self._open = {}, None, []
        probe = socket.create_server(("127.0.0.1", 0))
        self.port = probe.getsockname()[1]
        probe.close()
        if on:
            self.turn_on()

    @property
    def tv(self):
        return lgtv.Tv("127.0.0.1", KEY, ("aa:bb:cc:dd:ee:01",), "TV", port=self.port, secure=False)

    def turn_on(self, *_):
        if self._server is None:
            self._server = socket.create_server(("127.0.0.1", self.port))
            threading.Thread(target=self._accept, args=(self._server,), daemon=True).start()

    def turn_off(self):
        server, self._server = self._server, None
        if server is not None:
            server.shutdown(socket.SHUT_RDWR)
            server.close()
        self.hang_up()

    def hang_up(self):
        """Derruba as conexões abertas; a TV continua ligada."""
        for each in self._open:
            try:
                each.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        self._open = []

    def _accept(self, server):
        while True:
            try:
                client, _address = server.accept()
            except OSError:
                return
            self.connections += 1
            self._open.append(client)
            threading.Thread(target=self._serve, args=(client,), daemon=True).start()

    def _serve(self, client):
        with client, client.makefile("rb") as stream:
            try:
                while stream.readline().strip():
                    pass
                if self.silent:
                    time.sleep(5)
                    return
                client.sendall(b"HTTP/1.1 101 Switching Protocols\r\n\r\n")
                while (text := self._read(stream)) is not None:
                    if not self._answer(client, json.loads(text)):
                        return
            except (OSError, struct.error):
                return

    @staticmethod
    def _read(stream):
        first, second = struct.unpack("!BB", stream.read(2))
        assert second & 0x80, "o cliente tem de mascarar"
        size = second & 0x7F
        if size == 126:
            size = struct.unpack("!H", stream.read(2))[0]
        mask, data = stream.read(4), stream.read(size)
        if first & 0x0F == 0x8:
            return None
        if first & 0x0F == 0xA:
            return "{}"                      # o pong
        return bytes(byte ^ mask[index % 4] for index, byte in enumerate(data)).decode()

    @staticmethod
    def _send(client, message):
        """Com um ping antes e em dois pedaços, como o protocolo permite."""
        data = json.dumps(message).encode()
        half = len(data) // 2
        frames = struct.pack("!BB", 0x89, 1) + b"x"
        for head, part in ((0x01, data[:half]), (0x80, data[half:])):
            frames += (struct.pack("!BB", head, len(part)) if len(part) < 126 else struct.pack("!BBH", head, 126, len(part))) + part
        client.sendall(frames)

    def _answer(self, client, message):
        if message.get("type") == "register":
            return self._register(client, message)
        if "uri" not in message:
            return True
        if self.drop_next:
            self.drop_next -= 1
            return False
        payload = message.get("payload") or {}
        self.asked.append((message["uri"], payload))
        if message["uri"] == "ssap://pairing/setPin":
            right = payload["pin"] == CODE
            self._send(client, {"type": "response" if right else "error", "id": message["id"], "payload": {"returnValue": right}})
            if right:
                self._send(client, {"type": "registered", "id": self._pairing_id, "payload": {"client-key": self.key}})
            return True
        found = self._do(message["uri"], payload)
        self._send(client, {"type": "response", "id": "outro-pedido", "payload": {"returnValue": True}})
        kind = "error" if found is None else "response"
        self._send(client, {"type": kind, "id": message["id"], "payload": {"returnValue": found is not None, **(found or {})}})
        return True

    def _register(self, client, message):
        if self.register_errors:
            self.register_errors -= 1
            self._send(client, {"type": "error", "id": message["id"], "error": "500 not ready"})
            return False
        if message["payload"].get("client-key") != self.key:
            if self.unsigned_only and "signed" in message["payload"]["manifest"]:
                self._send(client, {"type": "error", "id": message["id"], "error": "403 blacklisted"})
                return True
            self.prompts += 1
            self._pairing_id = message["id"]
            self._send(client, {"type": "response", "id": message["id"], "payload": {"pairingType": self.pairing, "returnValue": True}})
            if self.pairing == "PROMPT" and message["payload"]["forcePairing"] and self.accepts:
                self._send(client, {"type": "registered", "id": message["id"], "payload": {"client-key": self.key}})
            return True
        self._send(client, {"type": "registered", "id": message["id"], "payload": {"client-key": self.key}})
        return True

    def _do(self, uri, payload):
        name = uri.rsplit("/", 1)[1]
        level = str if self.text_levels else int
        if name == "switchInput":
            if self.ignored_switches:
                self.ignored_switches -= 1
            else:
                self.app = "com.webos.app." + payload["inputId"].lower().replace("_", "")
            return {}
        if name == "launch":
            self.app = payload["id"]
            return {}
        if name == "getForegroundAppInfo":
            return {"appId": self.app}
        if name == "getinfo":
            return {"wiredInfo": {"macAddress": "AA:BB:CC:DD:EE:01"}, "wifiInfo": {"macAddress": "AA:BB:CC:DD:EE:02"}}
        if name == "getSystemInfo":
            return {"modelName": "OLED55"}
        if name == "getPowerState":
            return {"state": self.state, "processing": self.processing} if self.state else None
        if name == "getSystemSettings":
            return {"settings": {"backlight": level(self.light)}}
        if name == "createAlert":
            self._alerts["a1"] = payload["onclose"]
            return {"alertId": "a1"}
        if name == "closeAlert":
            change = self._alerts.pop(payload["alertId"])
            if change["uri"] == WRITE_URI:
                self.light = change["params"]["settings"]["backlight"]
            return {}
        if name == "getVolume":
            return {"volumeStatus": {"volume": level(self.volume), "muteStatus": self.muted, "adjustVolume": True,
                                     "soundOutput": self.sound_output}}
        if name == "setVolume":
            self.volume = payload["volume"]
            return {}
        if name == "setMute":
            self.muted = payload["mute"]
            return {}
        return None
