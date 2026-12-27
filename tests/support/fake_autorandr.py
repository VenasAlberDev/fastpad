"""autorandr de mentira: um programa no PATH que guarda os perfis em pastas, como o de verdade, e troca as telas do
`FakeMuffin`. Os perfis reais ficam fora do alcance (o HOME dos testes é temporário)."""
from __future__ import annotations

import os
from pathlib import Path

PROGRAM = r'''#!/usr/bin/python3
import json, os, subprocess, sys
from pathlib import Path
root = Path(os.environ["XDG_CONFIG_HOME"]) / "autorandr"
root.mkdir(parents=True, exist_ok=True)
state = Path(__file__).with_name("current")
with open(Path(__file__).with_name("calls"), "a") as calls:
    calls.write(json.dumps(sys.argv[1:]) + "\n")
if Path(__file__).with_name("broken").exists():
    sys.exit("autorandr quebrado")
options = dict(arg[2:].partition("=")[::2] for arg in sys.argv[1:])
if "save" in options:
    folder = root / options["save"]
    folder.mkdir(exist_ok=True)
    (folder / "config").write_text("agora")
    (folder / "setup").write_text("setup")
    state.write_text(options["save"])
elif "remove" in options:
    folder = root / options["remove"]
    if not folder.is_dir():
        sys.exit("Profile not found")
    if {each.name for each in folder.iterdir()} - {"config", "setup", "detected", "layout.json"}:
        input("Do you really want to remove? ")      # sem resposta, o de verdade também sai com erro e nada apaga
    for each in folder.iterdir():
        each.unlink()
    folder.rmdir()
elif "load" in options:
    folder = root / options["load"]
    if not folder.is_dir():
        sys.exit("Profile not found")
    if "dry-run" in options:                     # como o de verdade: a que já está apagada nem é citada
        lit = json.loads((folder / "layout.json").read_text())
        print("  XRANDR_OUTPUT_REGEXP = aviso do Python")
        print("xrandr --fb 1x1 --output eDP-9 --off" + "".join(
            f" --output {port} --mode {mode}" for each in lit for port, mode in each[5]) + " ")
        sys.exit()
    if (folder / "busy-crtc").exists() and options.get("skip-options") != "crtc":
        sys.exit("Failed to apply profile")
    layout = folder / "layout.json"
    if layout.exists():
        sys.path[:0] = json.loads(os.environ["FAKE_PATHS"])
        from system.displays import guard, muffin
        muffin.apply(guard.load_layout(json.loads(layout.read_text())), muffin.read().serial)
    os.utime(folder / "config")
    state.write_text(options["load"])
    script = folder / "postswitch"
    if script.exists():
        subprocess.call([str(script)])
else:
    now = state.read_text() if state.exists() else ""
    for folder in sorted(sorted(root.iterdir()), key=lambda each: -(each / "config").stat().st_mtime_ns):
        marks = " (detected)" if (folder / "detected").exists() else ""
        print(folder.name + marks + (" (current)" if folder.name == now else ""))
'''


class FakeAutorandr:
    def __init__(self, folder: Path, monkeypatch):
        folder.mkdir(parents=True, exist_ok=True)
        self.folder = folder
        self.config = folder / "config"
        self.profiles = self.config / "autorandr"
        self.profiles.mkdir(parents=True)
        program = folder / "bin" / "autorandr"
        program.parent.mkdir()
        program.write_text(PROGRAM)
        program.chmod(0o755)
        self.bin = program.parent
        monkeypatch.setenv("XDG_CONFIG_HOME", str(self.config))
        monkeypatch.setenv("PATH", f"{self.bin}:{os.environ['PATH']}")
        source = Path(__file__).resolve().parents[2] / "src"
        monkeypatch.setenv("FAKE_PATHS", f'["{source}"]')

    def add(self, name, *, detected=False, current=False, layout=None, script=None):
        import json
        folder = self.profiles / name
        folder.mkdir()
        for each in ("config", "setup"):
            (folder / each).write_text("antes")
        os.utime(folder / "config", (1, 1))     # antigo: o gravado ou aplicado no teste vem antes
        if detected:
            (folder / "detected").touch()
        if current:
            (self.bin / "current").write_text(name)
        if layout is not None:
            (folder / "layout.json").write_text(json.dumps(layout))
        if script is not None:
            (folder / "postswitch").write_text(script)
            (folder / "postswitch").chmod(0o755)
        return folder

    def break_it(self):
        (self.bin / "broken").touch()

    @property
    def calls(self):
        import json
        path = self.bin / "calls"
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []
