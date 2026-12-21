"""Launchers de jogos conhecidos que estão instalados: do sistema, em Flatpak e o AppImage do ES-DE."""
from __future__ import annotations

import os
import shlex
import shutil
from pathlib import Path

# (nome, executável, argumentos, identificador no Flatpak). Os argumentos abrem a tela própria para controle.
KNOWN = (
    ("Steam", "steam", "-bigpicture", "com.valvesoftware.Steam"),
    ("Heroic", "heroic", "--console", "com.heroicgameslauncher.hgl"),
    ("Lutris", "lutris", "", "net.lutris.Lutris"),
    ("Bottles", "bottles", "", "com.usebottles.bottles"),
    ("RetroArch", "retroarch", "", "org.libretro.RetroArch"),
    ("ES-DE", "es-de", "", "org.es_de.frontend"),
)
EXTRA_PATH = ("/usr/local/bin", "/usr/bin", "/usr/games", "/usr/local/games")     # o serviço pode não ter todos


def flatpak_folders():
    """Onde ficam os Flatpaks: do sistema e do usuário."""
    data = os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share"
    return [Path("/var/lib/flatpak/app"), Path(data) / "flatpak" / "app"]


def appimage_folders():
    home = Path.home()
    return [home / "Applications", home / "AppImages", home / ".local" / "bin"]


def search_path():
    return os.pathsep.join([*filter(None, os.environ.get("PATH", "").split(os.pathsep)), *EXTRA_PATH])


def _appimage(folders):
    """AppImage do ES-DE (ex.: ES-DE_x64.AppImage), que não se registra no sistema; None se não houver."""
    for folder in folders:
        try:
            found = sorted(file for file in folder.iterdir()
                           if file.name.lower().startswith("es-de") and file.suffix.lower() == ".appimage"
                           and os.access(file, os.X_OK))
        except OSError:
            continue
        if found:
            return str(found[0])
    return None


def installed_launchers(path=None, flatpaks=None, appimages=None):
    """[{"name", "command", "arguments"}] dos launchers conhecidos que estão instalados, na ordem de KNOWN."""
    path = search_path() if path is None else path
    flatpaks = flatpak_folders() if flatpaks is None else flatpaks
    found = []
    for name, executable, arguments, flatpak_id in KNOWN:
        native = shutil.which(executable, path=path)
        if native is None and executable == "es-de":
            native = _appimage(appimage_folders() if appimages is None else appimages)
        if native:
            found.append({"name": name, "command": shlex.quote(native), "arguments": arguments})
        if any((Path(folder) / flatpak_id / "current").exists() for folder in flatpaks):
            found.append({"name": f"{name} (Flatpak)" if native else name,
                          "command": f"flatpak run {flatpak_id}", "arguments": arguments})
    return found


def program_of(command):
    """O que identifica o programa de uma linha de comando: o Flatpak ou o nome do executável."""
    try:
        tokens = shlex.split(str(command or ""))
    except ValueError:
        return ""
    if not tokens:
        return ""
    name = Path(tokens[0]).name.lower()
    if name == "flatpak" and "run" in tokens:
        # entre o "run" e o identificador pode haver opções (--branch=stable, --command=...)
        name = next((token for token in tokens[tokens.index("run") + 1:] if not token.startswith("-")), "").lower()
    return name
