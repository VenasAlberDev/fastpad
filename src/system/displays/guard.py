#!/usr/bin/env python3
"""Processo que troca as telas e desfaz a troca se ninguém a confirmar.

É separado da janela para desfazer mesmo que ela trave ou feche. Fala por linhas de JSON: recebe na entrada o pedido
(`layout`, `serial` e `seconds`) e depois `"keep"` ou `"revert"`; responde na
saída com um evento por linha (`APPLIED`, `FAILED`, `KEPT`, `REVERTED`, `ABANDONED`, `SAFE`, `STUCK`). A entrada fechada sem resposta é a janela que morreu: desfaz na hora.

Também no pedido, se houver: `safe`, o conjunto que a pessoa vê com certeza (só a tela embutida), usado se as telas não voltarem, ou no lugar delas com
`distrust`; e `mark`, o descritor da trava de `hold`, já presa por quem pediu.
"""
from __future__ import annotations

import fcntl
import json
import logging
import os
import select
import signal
import subprocess
import sys
import time
from dataclasses import astuple
from pathlib import Path

if __package__ in (None, ""):                # aberto como programa, pelo caminho do arquivo
    sys.path[0] = str(Path(__file__).resolve().parents[2])

import paths  # noqa: E402
from system.displays import muffin  # noqa: E402
from system.displays.rules import LAYOUT_ENLARGED, DisplayState, Layout, Placement, enlarged, same_layout  # noqa: E402

LOG = logging.getLogger("fastpad.displays.guard")

APPLIED, FAILED, KEPT, REVERTED, ABANDONED, SAFE, STUCK = "applied", "failed", "kept", "reverted", "abandoned", "safe", "stuck"
KEEP, REVERT = "keep", "revert"
# Detalhe de `FAILED`: o `DisplayError`, "tipo: motivo do Muffin".
RETRIES = 3
RETRY_PAUSE_S = 0.5
HOLD_S = 0.5


def hold(path=None):
    """Marca, para os outros processos, que há uma prova: o que está nas telas não é escolha de ninguém ainda. A trava cai sozinha se este morrer. Sem a pasta, ou
    com a de outra prova, segue sem ela; quem só confere a prende por um instante. `path`: outra trava, em vez da de prova."""
    ends = time.monotonic() + HOLD_S
    try:
        mark = open(path or paths.display_trial_path(), "a")
        while True:
            try:
                fcntl.flock(mark, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return mark
            except BlockingIOError:
                if time.monotonic() > ends:
                    raise
                time.sleep(0.02)
    except OSError as exc:
        LOG.warning("The screens could not be marked as temporary: %s", exc)
        return None


def trial_running() -> bool:
    """Alguma janela do FastPad tem uma troca em prova? O que está nas telas pode não ficar."""
    return _held(paths.display_trial_path())


def temporary() -> bool:
    """O que está nas telas pode não ficar: há uma prova, ou o serviço espera a TV. Nada disso é escolha da pessoa."""
    return trial_running() or _held(paths.display_waiting_path())


def waiting() -> bool:
    """As telas são provisórias, à espera de que a TV mostre o computador?"""
    return _held(paths.display_waiting_path()) and not waiting_cancelled()


def cancel_waiting() -> None:
    """As telas que esperam a TV não devem mais voltar: o dono da espera lê isto na próxima conferência."""
    path = paths.display_waiting_path()
    if _held(path):
        try:
            path.write_text("cancelled", encoding="ascii")
        except OSError as exc:
            LOG.warning("Could not cancel what waits for the TV: %s", exc)


def waiting_cancelled() -> bool:
    try:
        return paths.display_waiting_path().stat().st_size > 0
    except OSError:
        return False


def _held(path) -> bool:
    try:
        with open(path, "a") as mark:
            fcntl.flock(mark, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return False
    except BlockingIOError:
        return True
    except OSError:
        return False


def dump_layout(layout: Layout) -> list:
    return [astuple(placement) for placement in layout]


def load_layout(raw) -> Layout:
    return tuple(Placement(x, y, scale, transform, primary, tuple((connector, mode) for connector, mode in outputs))
                 for x, y, scale, transform, primary, outputs in raw)


def _fits(state: DisplayState, layout: Layout) -> bool:
    """As telas de `layout` continuam conectadas e aceitam os mesmos modos."""
    return all((monitor := state.monitor(connector)) is not None and monitor.mode(mode) is not None
               for placement in layout for connector, mode in placement.outputs)


def restore(before: DisplayState) -> str:
    """Volta ao conjunto anterior: pelo Muffin e, se ele não obedecer, pelo xrandr."""
    previous = before.layout
    for attempt in range(RETRIES):
        if attempt:
            time.sleep(RETRY_PAUSE_S)
        try:
            state = muffin.read()
            if same_layout(state.layout, previous):
                return REVERTED
            if not _fits(state, previous):
                # A tela de antes foi desconectada: o Cinnamon já arrumou as que restam.
                LOG.warning("The previous monitors are no longer there; leaving the current layout")
                return ABANDONED
            muffin.apply(previous, state.serial)
            muffin.settle(previous)
            return REVERTED
        except muffin.DisplayError as exc:
            LOG.warning("Muffin did not restore the monitors (attempt %s): %s", attempt + 1, exc)
    return REVERTED if _restore_with_xrandr(before) else STUCK


def _undo(before: DisplayState, safe: Layout, distrust: bool) -> str:
    """Desfaz a troca. `distrust`: o que havia antes também não se sabe se aparece; vai direto a `safe`."""
    if safe and distrust and _show_safe(safe):
        return SAFE
    result = restore(before)
    return SAFE if result == STUCK and safe and _show_safe(safe) else result


def _show_safe(safe: Layout) -> bool:
    for attempt in range(RETRIES):
        if attempt:
            time.sleep(RETRY_PAUSE_S)
        try:
            state = muffin.read()
            if not _fits(state, safe):
                return False
            if not same_layout(state.layout, safe):
                muffin.apply(safe, state.serial)
                muffin.settle(safe)
            return True
        except muffin.DisplayError as exc:
            LOG.warning("Muffin did not show only the built-in screen (attempt %s): %s", attempt + 1, exc)
    return False


TURNS = "normal", "left", "inverted", "right"            # os `transform` 0 a 3 do Muffin; de 4 a 7, os mesmos espelhados


def xrandr_command(before: DisplayState, connected: list[str]) -> list[str]:
    command, active = ["xrandr"], set()
    for placement in before.layout:
        flipped, turn = divmod(placement.transform, 4)
        for connector, mode in placement.outputs:
            size, _at, rate = mode.partition("@")
            command += ["--output", connector, "--mode", size]
            command += ["--rate", f"{float(rate):.2f}"] if rate else []
            command += ["--pos", f"{placement.x}x{placement.y}"]
            command += ["--rotate", TURNS[turn], "--reflect", "x" if flipped else "normal"]
            if before.layout_mode == LAYOUT_ENLARGED:        # as posições contam com a tela ampliada
                ratio = f"{enlarged(before.layout) / placement.scale:g}"
                command += ["--scale", f"{ratio}x{ratio}"]
            if placement.primary and connector == placement.connectors[0]:
                command.append("--primary")
            active.add(connector)
    for connector in connected:
        if connector not in active:
            command += ["--output", connector, "--off"]
    return command


def _restore_with_xrandr(before: DisplayState) -> bool:
    try:
        listing = subprocess.run(["xrandr", "--current"], capture_output=True, text=True, timeout=10, check=True).stdout
        connected = [line.split()[0] for line in listing.splitlines() if " connected" in line]
        return subprocess.run(xrandr_command(before, connected), timeout=20).returncode == 0
    except (OSError, subprocess.SubprocessError) as exc:
        LOG.error("xrandr did not restore the monitors: %s", exc)
        return False


class _Stopped(Exception):
    """O sistema pediu para encerrar no meio da contagem."""


class _Lines:
    """Linhas da entrada, com tempo-limite. Direto do descritor: o `sys.stdin` guardaria uma resposta já lida, e o
    `select` esperaria por ela à toa."""

    def __init__(self, descriptor: int):
        self._descriptor, self._pending = descriptor, b""

    def waiting(self, seconds: float) -> bool:
        """Espera até `seconds`; True se já há o que ler, ou se a entrada fechou."""
        return b"\n" in self._pending or bool(select.select([self._descriptor], [], [], seconds)[0])

    def next(self, seconds: float | None = None) -> str:
        """A próxima linha, ou "" se a entrada fechou ou o tempo acabou."""
        deadline = None if seconds is None else time.monotonic() + seconds
        while b"\n" not in self._pending:
            left = None if deadline is None else max(0.0, deadline - time.monotonic())
            if not select.select([self._descriptor], [], [], left)[0]:
                return ""
            data = os.read(self._descriptor, 65536)
            if not data:
                return ""
            self._pending += data
        line, self._pending = self._pending.split(b"\n", 1)
        return line.decode("utf-8")


def run(source: _Lines, tell_window) -> int:
    request = json.loads(source.next())
    mark = os.fdopen(request["mark"], "a") if "mark" in request else hold()

    def tell(event, detail=""):
        if event != APPLIED and mark is not None:
            mark.close()                     # antes de avisar: quem ouve relê as telas, e agora elas valem
        tell_window(event, detail)
    try:
        state = muffin.read()
        if state.serial != request["serial"]:
            raise muffin.DisplayError(muffin.STALE, "the monitors changed since the choice")
    except muffin.DisplayError as exc:
        tell(FAILED, str(exc))
        return 1

    def stop(*_args):
        raise _Stopped
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, signal.SIG_IGN)
    signal.signal(signal.SIGHUP, signal.SIG_IGN)
    answer, wanted, safe = REVERT, load_layout(request["layout"]), load_layout(request.get("safe") or ())
    try:
        try:
            muffin.apply(wanted, state.serial)
        except muffin.DisplayError as exc:
            # Sem resposta, a troca pode ter sido feita pela metade: `restore` confere.
            result = _undo(state, safe, False) if exc.kind == muffin.UNAVAILABLE else None
            tell(result if result in (SAFE, STUCK) else FAILED, str(exc))
            return 1
        tell(APPLIED)
        ends = time.monotonic() + request["seconds"]
        muffin.settle(wanted, lambda pause: source.waiting(min(pause, max(0.0, ends - time.monotonic()))) or time.monotonic() >= ends)
        answer = KEEP if source.next(max(0.0, ends - time.monotonic())) == json.dumps(KEEP) else REVERT
    except _Stopped:
        LOG.info("Asked to stop before the answer; restoring the monitors")
    signal.signal(signal.SIGTERM, signal.SIG_IGN)        # a volta não pode ser interrompida
    if answer == KEEP:
        tell(KEPT)
        return 0
    result = _undo(state, safe, bool(request.get("distrust")))
    tell(result)
    return 0 if result != STUCK else 1


def main() -> int:
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(name)s: %(message)s")

    def tell(event, detail=""):
        try:
            print(json.dumps([event, detail]), flush=True)
        except OSError:                      # a janela já não está lá para ouvir
            sys.stdout = None
    return run(_Lines(sys.stdin.fileno()), tell)


if __name__ == "__main__":
    raise SystemExit(main())
