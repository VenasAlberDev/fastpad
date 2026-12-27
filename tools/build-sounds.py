#!/usr/bin/env python3
"""Gera os sons do programa (`src/resources/sounds/`) e os créditos deles, a partir dos pacotes originais.

    python3 tools/build-sounds.py PASTA        # pede ffmpeg e python3-numpy

PASTA tem os dois pacotes, baixados à mão e fora do git:
- `01-kenney-interface-sounds/`: Kenney, Interface Sounds (kenney.nl);
- `02-noah-kuehne-menu-sounds-v2/`: Noah Kühne, Menu Sounds V2.

Cada som tem o silêncio inicial cortado e o volume igualado por função. Para trocar um som, mude a linha dele em `TAKES`.
"""
from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "src" / "resources" / "sounds"
RATE = 48000

KENNEY = "01-kenney-interface-sounds/Audio"
NOAH = "02-noah-kuehne-menu-sounds-v2/Menu_Sounds_V2_byNoahKuehne_wav DIST"
# Letra da fonte: pasta e o que vem antes e depois do nome do som.
SOURCES = {
    "K": (KENNEY, "", ".ogg"),
    "M": (f"{NOAH}/Metallic", "Menu_Sounds_V2_Metallic_", ".wav"),
    "O": (f"{NOAH}/Modern", "Menu_Sounds_V2_Modern_", ".wav"),
    "I": (f"{NOAH}/Minimalistic", "Menu_Sounds_V2_Minimalistic_", ".wav"),
    "S": (f"{NOAH}/SynthOrGlitch", "Menu_Sound_V2_SoG_", ".wav"),
    "T": (f"{NOAH}/Text_Input_Sounds", "TEXT_SOUND_", ".wav"),
}


class Take(NamedTuple):
    """De onde vem um som ("letra:nome") e o que muda nele."""
    source: str
    semitones: int = 0
    start_ms: int = 0           # onde começa, depois do silêncio inicial
    cut_ms: int = 0             # quanto dura
    backwards: bool = False
    gain_db: int = 0            # sobre o nível da função
    attack_ms: int = 0          # entrada gradual, no lugar do estalo
    soften_hz: int = 0          # tira aos poucos os agudos acima disto
    note_cuts: tuple = ()       # em ms, onde cada nota começa e a última acaba: tocadas na ordem inversa, com eco
    two_notes: tuple = ()       # em ms, (começo, fim) da primeira batida e da segunda, na ordem em que tocam
    gap_ms: int = 0             # entre o começo de uma batida e o da outra, com `two_notes`
    release_ms: int = 0         # saída gradual (no máximo um terço do som), antes de inverter
    glide: tuple = ()           # semitons, (no começo, no fim): o tom muda aos poucos, no lugar de `semitones`

    @property
    def path(self) -> str:
        letter, name = self.source.split(":")
        folder, before, after = SOURCES[letter]
        return f"{folder}/{before}{name}{after}"

    @property
    def author(self) -> str:
        return "Kenney" if self.source.startswith("K:") else "Noah Kühne"

    @property
    def changes(self) -> str:
        said = []
        if self.semitones:
            said.append(f"{abs(self.semitones)} semitones {'up' if self.semitones > 0 else 'down'}")
        if self.start_ms:
            said.append(f"from {self.start_ms} ms on")
        if self.cut_ms:
            said.append(f"cut at {self.cut_ms} ms")
        if self.backwards:
            said.append("played backwards")
        if self.attack_ms:
            said.append(f"{self.attack_ms} ms fade in")
        if self.soften_hz:
            said.append(f"treble softened above {self.soften_hz} Hz")
        if self.note_cuts:
            said.append("notes in reverse order, with an echo")
        if self.two_notes:
            first, second = self.two_notes
            said.append(f"two notes, {first[0]}-{first[1]} ms and {second[0]}-{second[1]} ms, {self.gap_ms} ms apart")
        if self.release_ms:
            said.append(f"up to {self.release_ms} ms fade out")
        if self.glide:
            said.append(f"pitch gliding from {self.glide[0]:+} to {self.glide[1]:+} semitones")
        return ", ".join(said)


# Volume de cada função, em dB com a ponderação A: o que se repete mais é mais baixo. Os de switch e
# checkbox são curtos e, no nível dos outros, soavam baixos.
LEVELS = {
    "navigate_up": -30, "navigate_down": -30, "navigate_side": -30, "tab": -26, "scroll": -39, "click": -27,
    "select": -25, "back": -25, "switch_on": -22, "switch_off": -20, "check_on": -21, "check_off": -21,
    "window_open": -24, "window_close": -24, "app_open": -22, "app_close": -22, "launcher_open": -22,
    "launcher_close": -22, "error": -24, "item_up": -30, "item_down": -30, "item_side": -30,
    "mouse_on": -28, "mouse_off": -28, "press": -31, "erase": -27, "reveal_on": -27, "reveal_off": -27, "page": -33,
    "shift_on": -35, "shift_lock": -35, "shift_off": -35,
}
# Escolhidos de ouvido pelo desenvolvedor (2026-12-24). `navigate_*` é o andar entre os aplicativos do Launcher; `item_*`, o dos
# demais itens; `mouse_off` são as três notas de `mouse_on`, descendo. As Configurações abrem e fecham como o Launcher.
# O original dos switches são duas batidas: ligar fica com a segunda, mais aguda, e desligar com a primeira, que desce. O de `tab` também: fica só a primeira, que sobe. O original de `press` tem duas batidas: o corte deixa só a primeira.
# As teclas especiais do login e do bloqueio são de 2026-12-27: `erase` é o `click` ao contrário, com o tom caindo; mostrar a senha e o
# Shift têm uma amostra cada, mais grave ao desligar e, no Shift travado, mais aguda.
# `page` e `shift_*` são mais baixos que o clique de propósito: iguais na medida, soaram muito altos, por serem agudos e longos.
# Abrir e fechar um programa são as mesmas duas notas, em ordem trocada: fechar desce, abrir sobe.
TAKES = {
    "navigate_up": Take("M:HOVER_SHORT", semitones=-2),
    "navigate_down": Take("M:HOVER_SHORT", semitones=-2),
    "navigate_side": Take("M:HOVER_SHORT"),
    "tab": Take("K:switch_002", cut_ms=60),
    "scroll": Take("K:scroll_001", cut_ms=30, attack_ms=6, soften_hz=1500),
    "click": Take("T:LETTER_SHORT", semitones=10),
    "select": Take("T:ENTER"),
    "back": Take("T:BACKSPACE"),
    "switch_on": Take("K:switch_006", start_ms=102),
    "switch_off": Take("K:switch_006", semitones=-4, cut_ms=60),
    "check_on": Take("K:select_002"),
    "check_off": Take("K:select_002", semitones=-5),
    "window_open": Take("I:FORWARD", cut_ms=130, gain_db=-4),
    "window_close": Take("I:BACKWARD", cut_ms=130, gain_db=-4),
    "app_open": Take("I:BACKWARD", semitones=-5, two_notes=((50, 245), (0, 50)), gap_ms=70),
    "app_close": Take("I:BACKWARD", semitones=-5, two_notes=((0, 50), (50, 245)), gap_ms=70),
    "launcher_open": Take("I:FORWARD", gain_db=-2),
    "launcher_close": Take("I:BACKWARD", gain_db=-2),
    "error": Take("I:ERROR"),
    "item_up": Take("T:LETTER_SHORT", semitones=5),
    "item_down": Take("T:LETTER_SHORT", semitones=5),
    "item_side": Take("T:LETTER_SHORT", semitones=3),
    "mouse_on": Take("K:confirmation_001"),
    "mouse_off": Take("K:confirmation_001", note_cuts=(0, 60, 137, 215)),
    "press": Take("S:CLICK", cut_ms=32),
    "erase": Take("T:LETTER_SHORT", backwards=True, attack_ms=1, release_ms=60, glide=(8, -18)),
    "reveal_on": Take("K:glass_001", cut_ms=200, attack_ms=1, release_ms=60),
    "reveal_off": Take("K:glass_001", semitones=-5, cut_ms=200, attack_ms=1, release_ms=60),
    "page": Take("M:HOVER_SHORT_TWO", attack_ms=1, release_ms=60),
    "shift_on": Take("K:switch_007", attack_ms=1, release_ms=60),
    "shift_lock": Take("K:switch_007", semitones=4, attack_ms=1, release_ms=60),
    "shift_off": Take("K:switch_007", semitones=-5, attack_ms=1, release_ms=60),
}


def read(path):
    import numpy as np
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(float).reshape(-1, 2)


def loudness(sound) -> float:
    """O maior nível (ponderação A) numa janela de 50 ms: aproxima o volume percebido."""
    import numpy as np
    window, mono = RATE // 20, sound.mean(1)
    mono = np.pad(mono, (0, max(0, 2 * window - len(mono))))
    square = np.fft.rfftfreq(len(mono), 1 / RATE) ** 2
    weight = 12194**2 * square**2 / ((square + 20.6**2) * np.sqrt((square + 107.7**2) * (square + 737.9**2))
                                     * (square + 12194**2)) * 1.2589
    power = np.cumsum(np.r_[0, np.fft.irfft(np.fft.rfft(mono) * weight, len(mono)) ** 2])
    return 10 * np.log10((power[window:] - power[:-window]).max() / window + 1e-12)


def descend(sound, cuts):
    """As notas na ordem inversa, cada uma no seu sentido normal, com o eco de volta."""
    import numpy as np
    per_ms, echo_ms = RATE // 1000, 200
    ramp = np.linspace(0, 1, 2 * per_ms)[:, None]
    notes = []
    for start, end in zip(cuts, cuts[1:]):
        note = sound[start * per_ms:end * per_ms].copy()
        note[:len(ramp)] *= ramp
        note[-len(ramp):] *= ramp[::-1]
        notes.append(note * .14 / np.sqrt((note ** 2).mean()))
    melody = np.concatenate(notes[::-1])
    melody *= np.linspace(1, .6, len(melody))[:, None]
    mixed = np.zeros((len(melody) + echo_ms * per_ms, 2))
    mixed[:len(melody)] += melody
    mixed[echo_ms * per_ms:] += melody * np.linspace(.22, .04, len(melody))[:, None]
    return np.clip(mixed, -1, 1)


def shift(sound, semitones):
    import numpy as np
    speed = 2 ** (semitones / 12)
    moments = np.arange(int(len(sound) / speed)) * speed
    return np.stack([np.interp(moments, np.arange(len(sound)), sound[:, side]) for side in (0, 1)], 1)


def glide(sound, first, last):
    """O tom vai de `first` a `last` semitons, aos poucos."""
    import numpy as np
    moments = np.cumsum(2 ** (np.linspace(first, last, 4 * len(sound)) / 12))
    moments = moments[moments < len(sound) - 1]
    return np.stack([np.interp(moments, np.arange(len(sound)), sound[:, side]) for side in (0, 1)], 1)


def join_notes(sound, take):
    """As duas batidas de `two_notes`, com a mesma força; a segunda morre aos poucos."""
    import numpy as np
    per_ms, gap = RATE // 1000, take.gap_ms * RATE // 1000
    notes = []
    for start, end in take.two_notes:
        note = shift(sound[start * per_ms:end * per_ms], take.semitones)
        notes.append(note / np.sqrt((note[:75 * per_ms] ** 2).mean()))
    notes[0] = notes[0][:gap + 10 * per_ms]
    notes[1] *= np.exp(-np.arange(len(notes[1])) / RATE / .07)[:, None]
    mixed = np.zeros((max(len(notes[0]), gap + len(notes[1])), 2))
    for note, begin in zip(notes, (0, gap)):
        note[:2 * per_ms] *= np.linspace(0, 1, 2 * per_ms)[:, None]
        end = min(len(note) // 2, 25 * per_ms)
        note[-end:] *= (np.cos(np.linspace(0, np.pi, end)) / 2 + .5)[:, None]
        mixed[begin:begin + len(note)] += note
    return mixed


def build(packs, event, take):
    import numpy as np
    sound = read(packs / take.path)
    if take.note_cuts:
        sound = descend(sound, take.note_cuts)
    level = abs(sound).max(1)
    heard = np.where(level > level.max() * .01)[0]
    sound = sound[max(0, heard[0] - 24):heard[-1] + 1]
    sound = sound[RATE * take.start_ms // 1000:]
    if take.cut_ms:
        sound = sound[:RATE * take.cut_ms // 1000]
    if take.release_ms:
        end = min(len(sound) // 3, RATE * take.release_ms // 1000)
        sound = sound.copy()
        sound[-end:] *= (np.cos(np.linspace(0, np.pi, end)) / 2 + .5)[:, None]
    if take.backwards:
        sound = sound[::-1]
    if take.two_notes:
        sound = join_notes(sound, take)
    elif take.glide:
        sound = glide(sound, *take.glide)
    elif take.semitones:
        sound = shift(sound, take.semitones)
    if take.soften_hz:
        pitch = np.fft.rfftfreq(2 * len(sound), 1 / RATE)[:, None]
        spectrum = np.fft.rfft(sound, 2 * len(sound), axis=0) / (1 + (pitch / take.soften_hz) ** 2)
        sound = np.fft.irfft(spectrum, axis=0)[:len(sound)]
    if take.attack_ms:
        rise = RATE * take.attack_ms // 1000
        sound = sound.copy()
        sound[:rise] *= np.sin(np.linspace(0, np.pi / 2, rise))[:, None] ** 2
    # O que tem saída própria, ou acaba no ponto mais alto por estar invertido, só perde o estalo.
    fade = min(len(sound) // 4, int(RATE * (.001 if take.release_ms else .008)))
    sound = sound.copy()
    sound[-fade:] *= np.linspace(1, 0, fade)[:, None]
    headroom = -3 - 20 * np.log10(abs(sound).max())
    sound *= 10 ** (min(LEVELS[event] + take.gain_db - loudness(sound), headroom) / 20)
    target = OUTPUT / f"{event}.ogg"
    target.parent.mkdir(parents=True, exist_ok=True)
    # bitexact: gerar de novo dá os mesmos bytes, e o git só mostra o som que mudou.
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-",
                    "-map_metadata", "-1", "-c:a", "libvorbis", "-q:a", "5", "-flags:a", "+bitexact",
                    "-fflags", "+bitexact", str(target)], input=sound.astype(np.float32).tobytes(), check=True)


def credits() -> str:
    lines = [
        "# Sound credits", "",
        "Generated by `tools/build-sounds.py`. FastPad's sounds come from two packs:", "",
        "- **Interface Sounds**, by Kenney (<https://kenney.nl>), "
        "[CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/).",
        "- **Menu Sounds V2**, by Noah Kühne, [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).", "",
        "All of them were modified: leading silence trimmed, volume adjusted, a short fade at the end and conversion to "
        "Ogg Vorbis. Other changes are in the table.", "",
        "| File | Author | Original | Other changes |", "|---|---|---|---|",
    ]
    lines += [f"| `{event}.ogg` | {take.author} | `{Path(take.path).name}` | {take.changes or '—'} |"
              for event, take in TAKES.items()]
    return "\n".join(lines) + "\n"


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    packs = Path(sys.argv[1])
    missing = sorted({take.path for take in TAKES.values() if not (packs / take.path).is_file()})
    if missing:
        print("Faltam em", packs, *missing, sep="\n  ")
        return 1
    with ThreadPoolExecutor(4) as pool:
        jobs = [pool.submit(build, packs, event, take) for event, take in TAKES.items()]
        for job in jobs:
            job.result()
    (OUTPUT / "CREDITS.md").write_text(credits(), encoding="utf-8")
    print(f"{len(jobs)} sons em {OUTPUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
