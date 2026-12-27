"""Carregado pelo Python do AppImage antes do FastPad: separa o ambiente do pacote do ambiente dos programas abertos.

O AppRun muda LD_LIBRARY_PATH, PATH e outras variáveis para achar as bibliotecas do pacote e guarda o valor de antes em
FASTPAD_ORIG_*. Um programa do sistema (Steam, Heroic, um script) que as recebesse carregaria bibliotecas erradas.
"""
import ctypes.util
import os
import subprocess
from pathlib import Path

ORIGINAL = "FASTPAD_ORIG_"
# As que o AppRun muda; as que não existiam antes são retiradas.
CHANGED = ("PATH", "LD_LIBRARY_PATH", "LD_PRELOAD", "PYTHONHOME", "PYTHONPATH", "PYTHONNOUSERSITE",
           "PYTHONDONTWRITEBYTECODE", "GI_TYPELIB_PATH", "GDK_PIXBUF_MODULE_FILE", "GSETTINGS_SCHEMA_DIR", "XDG_DATA_DIRS",
           "GIO_MODULE_DIR", "GIO_EXTRA_MODULES", "GTK_MODULES", "GTK_PATH", "GTK_EXE_PREFIX", "GTK_IM_MODULE_FILE")
RUNTIME = ("APPDIR", "APPIMAGE", "ARGV0", "OWD")      # postas pelo próprio AppImage


def child_environment(environment, command, appdir):
    """O ambiente com que `command` (o programa, ou a lista com os argumentos) deve ser aberto: o do pacote só para as
    ferramentas dele (xdotool, wmctrl), também quando é outro programa que as chama (`sh -c '… exec "$@"' sh xdotool`)."""
    words = [os.fsdecode(word) for word in ([command] if isinstance(command, (str, bytes, os.PathLike)) else command)]
    executable = words[0]
    if any(word.startswith(f"{appdir}/usr/bin/") for word in words):
        return dict(environment)
    child = {name: value for name, value in environment.items()
             if name not in CHANGED and name not in RUNTIME and not name.startswith(ORIGINAL)}
    for name in CHANGED:
        if ORIGINAL + name in environment:
            child[name] = environment[ORIGINAL + name]
    if executable.startswith(f"{appdir}/bin/") and "APPIMAGE" in environment:
        child["APPIMAGE"] = environment["APPIMAGE"]      # o outro processo do FastPad abre pelo mesmo arquivo
    return child


def bundled_library(name, folder):
    """O nome de `lib<name>.so.N` do pacote, ou None. O `find_library` do Python só procura no sistema."""
    return next((path.name for path in sorted(Path(folder).glob(f"lib{name}.so*"))), None)


def install(appdir):
    popen_init, find_library = subprocess.Popen.__init__, ctypes.util.find_library

    def clean_init(self, args, *positional, **options):
        if len(positional) < 10:        # `env` é o 11º argumento; ninguém o passa por posição
            words = [args] if isinstance(args, (str, bytes, os.PathLike)) else list(args)
            if options.get("executable"):
                words[0] = options["executable"]
            environment = options.get("env")
            options["env"] = child_environment(os.environ if environment is None else environment, words, appdir)
        popen_init(self, args, *positional, **options)

    subprocess.Popen.__init__ = clean_init
    ctypes.util.find_library = lambda name: (
        bundled_library(name, f"{appdir}/usr/lib/x86_64-linux-gnu") or find_library(name))


if os.environ.get("APPDIR") and __file__.startswith(os.environ["APPDIR"]):
    install(os.environ["APPDIR"])
