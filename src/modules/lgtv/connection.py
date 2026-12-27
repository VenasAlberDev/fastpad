"""A conversa com a TV: WebSocket (RFC 6455) na porta 3001, com o cadastro. Só a biblioteca padrão.

O cliente WebSocket parte do que há no lgtvremote-cli (MIT; o crédito e a licença estão em `registration.py`).
"""
from __future__ import annotations

import base64
import json
import os
import socket
import ssl
import struct
import threading
import time

from ..tv_contract import NotAuthorized, Refused, Unreachable
from . import registration

PORT = 3001
REACH_S = 1.0                                # desligada, a TV não responde: não vale esperar mais
ANSWER_S = 5.0
LARGEST = 4 * 1024 * 1024                    # bytes de uma mensagem; mais que isso não é a TV
TEXT, BINARY, CLOSE, PING, PONG = 0x1, 0x2, 0x8, 0x9, 0xA


class _Socket:
    """Mensagens de texto por WebSocket. Toda espera tem um fim (`deadline`, de `time.monotonic()`)."""

    def __init__(self, host: str, port: int, secure: bool, reach: float, answer: float):
        self._buffer = b""
        self._raw = socket.create_connection((host, port), timeout=reach)
        try:
            self._raw.settimeout(answer)
            if secure:
                context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
                context.check_hostname, context.verify_mode = False, ssl.CERT_NONE      # o certificado da TV é dela mesma
                self._raw = context.wrap_socket(self._raw)
            self._handshake(host, port, time.monotonic() + answer)
        except BaseException:
            self._raw.close()
            raise

    def _handshake(self, host: str, port: int, deadline: float) -> None:
        key = base64.b64encode(os.urandom(16)).decode()
        self._raw.sendall((f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        while b"\r\n\r\n" not in self._buffer:
            if len(self._buffer) > 65536:
                raise ConnectionError("not a WebSocket")
            self._fill(deadline)
        head, self._buffer = self._buffer.split(b"\r\n\r\n", 1)
        if b" 101" not in head.split(b"\r\n", 1)[0]:
            raise ConnectionError("not a WebSocket")

    def _fill(self, deadline: float) -> None:
        left = deadline - time.monotonic()
        if left <= 0:
            raise TimeoutError("no answer in time")
        self._raw.settimeout(left)
        chunk = self._raw.recv(65536)
        if not chunk:
            raise ConnectionError("connection closed")
        self._buffer += chunk

    def _take(self, size: int, deadline: float) -> bytes:
        while len(self._buffer) < size:
            self._fill(deadline)
        taken, self._buffer = self._buffer[:size], self._buffer[size:]
        return taken

    def _frame(self, deadline: float) -> tuple[bool, int, bytes]:
        first, second = self._take(2, deadline)
        size = second & 0x7F
        if size == 126:
            size = struct.unpack("!H", self._take(2, deadline))[0]
        elif size == 127:
            size = struct.unpack("!Q", self._take(8, deadline))[0]
        if size > LARGEST:
            raise ConnectionError("message too large")
        mask = self._take(4, deadline) if second & 0x80 else b""
        data = self._take(size, deadline)
        return bool(first & 0x80), first & 0x0F, _masked(data, mask) if mask else data

    def receive(self, deadline: float) -> str:
        parts = b""
        while True:
            final, kind, data = self._frame(deadline)
            if kind == CLOSE:
                raise ConnectionError("closed by the TV")
            if kind == PING:
                self._write(PONG, data)
            elif kind != PONG:
                parts += data
                if len(parts) > LARGEST:
                    raise ConnectionError("message too large")
                if final:
                    return parts.decode("utf-8", "replace")

    def send(self, text: str) -> None:
        self._write(TEXT, text.encode())

    def _write(self, kind: int, data: bytes) -> None:
        size, mask = len(data), os.urandom(4)
        if size < 126:
            head = struct.pack("!BB", 0x80 | kind, 0x80 | size)
        elif size < 65536:
            head = struct.pack("!BBH", 0x80 | kind, 0x80 | 126, size)
        else:
            head = struct.pack("!BBQ", 0x80 | kind, 0x80 | 127, size)
        self._raw.settimeout(ANSWER_S)
        self._raw.sendall(head + mask + _masked(data, mask))

    def close(self) -> None:
        try:
            self._write(CLOSE, b"")
        except OSError:
            pass
        self._raw.close()


def _masked(data: bytes, mask: bytes) -> bytes:
    return bytes(byte ^ mask[index % 4] for index, byte in enumerate(data))


class Connection:
    """Uma conexão já cadastrada. `request` serve a várias threads, um pedido de cada vez. `register=False`: a que vai parear."""

    def __init__(self, tv, *, reach: float = REACH_S, answer: float = ANSWER_S, register: bool = True):
        self._lock, self._next, self._answer = threading.Lock(), 0, answer
        try:
            self._socket = _Socket(tv.host, tv.port, tv.secure, reach, answer)
        except OSError as exc:
            raise Unreachable(f"the TV does not answer: {exc}") from exc
        self._registration = ""
        try:
            if register:
                self._register(tv)
        except BaseException:
            self._socket.close()
            raise

    def _register(self, tv) -> None:
        kind, _answer = self._exchange({"type": "register", "payload": registration.payload(tv.key, signed=tv.signed)})
        if kind == "registered":
            return
        if kind == "response":               # em vez de aceitar a chave, a TV perguntou à pessoa: não se insiste
            raise NotAuthorized("the TV asks for pairing")
        raise Refused("the TV refused the registration")

    def ask_pairing(self, *, signed: bool) -> bool:
        """A TV passa a mostrar um código; False: ela só pergunta se aceita, sem código."""
        kind, answer = self._exchange({"type": "register", "payload": registration.payload(signed=signed)})
        if kind != "response":
            raise Refused("the TV refused the pairing")
        self._registration = f"fastpad-{self._next}"
        return str(answer.get("pairingType")).upper() == "PIN"

    def confirm_pairing(self, code: str, seconds: float) -> str:
        """Manda o código, se houver, e espera a chave."""
        message = {"type": "request", "uri": "ssap://pairing/setPin", "payload": {"pin": code}} if code else None
        kind, answer = self._exchange(message, also=self._registration, until="client-key", seconds=seconds)
        key = answer.get("client-key")
        if kind == "error" or not isinstance(key, str) or not key:
            raise Refused("the TV did not accept the pairing")
        return key

    def request(self, uri: str, payload: dict | None = None) -> dict:
        message = {"type": "request", "uri": uri}
        if payload is not None:
            message["payload"] = payload
        kind, answer = self._exchange(message)
        if kind == "error" or answer.get("returnValue") is False:
            raise Refused(f"the TV refused {uri}")
        return answer

    def _exchange(self, message: dict | None, *, also: str = "", until: str = "", seconds: float = 0) -> tuple[str, dict]:
        """Manda e espera a resposta deste pedido, ou do `also`; as de outros, atrasadas, são ignoradas. `until`: só serve
        a que tem este campo, ou um erro."""
        with self._lock:
            self._next += 1
            number = f"fastpad-{self._next}"
            deadline = time.monotonic() + (seconds or self._answer)
            try:
                if message is not None:
                    self._socket.send(json.dumps({**message, "id": number}))
                while True:
                    found = _parsed(self._socket.receive(deadline))
                    if found.get("id") not in (number, also or number):
                        continue
                    kind, payload = str(found.get("type")), found.get("payload")
                    payload = payload if isinstance(payload, dict) else {}
                    if not until or until in payload or kind == "error" or payload.get("returnValue") is False:
                        return kind, payload
            except OSError as exc:
                raise Unreachable(f"the TV stopped answering: {exc}") from exc

    def close(self) -> None:
        self._socket.close()


def _parsed(text: str) -> dict:
    try:
        found = json.loads(text)
    except ValueError:
        return {}
    return found if isinstance(found, dict) else {}
