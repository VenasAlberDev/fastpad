"""Janelas X11 dos aplicativos: achar e ativar, com xdotool, wmctrl e xwininfo."""
from __future__ import annotations

import logging
import re
import shlex
import shutil
import subprocess
from pathlib import Path

LOG = logging.getLogger("fastpad")


def _tool_output(args, timeout=1.5):
    """Roda uma ferramenta X11 e devolve a saída (texto) ou None se falhou/não existe."""
    executable = shutil.which(args[0])
    if not executable:
        return None
    try:
        result = subprocess.run([executable, *args[1:]], capture_output=True, text=True,
                                timeout=timeout, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return result.stdout if result.returncode == 0 else None


def app_window_name_variants(app):
    """Nomes plausíveis do título da janela: "Steam (Big Picture)" também aparece como "Steam"."""
    name = str((app or {}).get("name", "")).strip()
    variants = [name] if name else []
    short = re.sub(r"\s*[\(\[].*?[\)\]]", "", name).strip()
    if short and short not in variants:
        variants.append(short)
    return variants


def app_window_class_hints(app):
    """Nome do executável (ex.: "steam", "heroic"): costuma ser a classe WM_CLASS da janela."""
    command = str((app or {}).get("command", "")).strip()
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = []
    if not tokens:
        return []
    base = Path(tokens[0]).name
    hints = [base] if base and base != "flatpak" else []
    if base == "flatpak" and "run" in tokens:
        try:
            hints.append(tokens[tokens.index("run") + 1].rsplit(".", 1)[-1])
        except (ValueError, IndexError):
            pass
    return hints


def _window_geometry(window_id):
    """(viewable, largura, altura) de uma janela X11; None se não der para ler."""
    info = _tool_output(["xwininfo", "-id", str(window_id)])
    if not info:
        return None
    width = height = 0
    viewable = False
    for line in info.splitlines():
        line = line.strip()
        if line.startswith("Width:"):
            width = int(line.split(":", 1)[1])
        elif line.startswith("Height:"):
            height = int(line.split(":", 1)[1])
        elif line.startswith("Map State:"):
            viewable = "IsViewable" in line
    return viewable, width, height


def find_app_window_ids(app, pids=(), own_pid=None):
    """Janelas X11 do aplicativo, da mais provável para a menos provável.

    O título nem sempre contém o nome configurado (a Steam em Big Picture chama-se "Steam"),
    então também procura pela classe da janela (executável) e pelos PIDs do app. Janelas
    visíveis e grandes vêm antes; janelinhas auxiliares (CEF/tray) são descartadas.
    """
    if not shutil.which("xdotool"):
        return []
    queries = []
    for name in app_window_name_variants(app):
        queries.append(["search", "--name", re.escape(name)])
    for hint in app_window_class_hints(app):
        queries.append(["search", "--class", f"^{re.escape(hint)}"])
        queries.append(["search", "--classname", f"^{re.escape(hint)}"])
    for pid in pids:
        queries.append(["search", "--pid", str(int(pid))])
    found = []
    for query in queries:
        output = _tool_output(["xdotool", *query]) or ""
        for token in output.split():
            if token.isdigit() and token not in found:
                found.append(token)
    own = set()
    if own_pid:
        own = set((_tool_output(["xdotool", "search", "--pid", str(int(own_pid))]) or "").split())
    ranked = []
    for order, window_id in enumerate(found):
        if window_id in own:
            continue
        geometry = _window_geometry(window_id)
        if geometry is None:
            ranked.append((1, 0, order, window_id))      # sem xwininfo: mantém a ordem da busca
            continue
        viewable, width, height = geometry
        if width < 200 or height < 150:
            continue
        ranked.append((0 if viewable else 1, -(width * height), order, window_id))
    ranked.sort()
    return [item[3] for item in ranked]


def activate_window_id(window_id):
    """Pede ao gerenciador de janelas que ative (e des-minimize) a janela; True se aceitou."""
    for command in (["xdotool", "windowactivate", str(window_id)],
                    ["wmctrl", "-i", "-a", hex(int(window_id))]):
        if _tool_output(command, timeout=2) is not None:
            return True
    return False


def request_activation(xid):
    """Último recurso de uma tela nossa para ganhar o foco. Devolve a ferramenta que rodou, ou None.

    Diferente de `activate_window_id`, não insiste com a outra ferramenta se a primeira rodou sem sucesso.
    """
    for command in (("xdotool", "windowactivate", str(xid)), ("wmctrl", "-i", "-a", hex(xid))):
        executable = shutil.which(command[0])
        if not executable:
            continue
        try:
            subprocess.run([executable, *command[1:]], stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=1.5, check=False)
            return command[0]
        except (OSError, subprocess.TimeoutExpired):
            continue
    return None


def activate_window_by_title(title):
    """Ativa a primeira janela cujo título contém `title`; True se alguma ferramenta conseguiu."""
    for command in (["wmctrl", "-a", title],
                    ["xdotool", "search", "--name", title, "windowactivate"]):
        if _tool_output(command, timeout=2) is not None:
            return True
    return False


def minimize_active_window():
    """Minimiza a janela em foco; True se deu certo."""
    return _tool_output(["xdotool", "getactivewindow", "windowminimize"]) is not None


def toggle_maximize_active_window():
    """Maximiza a janela em foco ou a restaura; True se deu certo."""
    return _tool_output(["wmctrl", "-r", ":ACTIVE:", "-b", "toggle,maximized_vert,maximized_horz"]) is not None


def close_active_window():
    """Pede à janela em foco que feche, como o X da barra dela; True se deu certo."""
    return _tool_output(["wmctrl", "-c", ":ACTIVE:"]) is not None


def activate_window_id_later(window_id):
    """Ativa a janela de novo em 0,35 s, num processo separado que sobrevive a quem chamou.

    Ao fechar o Launcher, o gerenciador pode devolver o foco à janela que estava antes (ex.: Heroic) e
    roubar o da que acabou de ser ativada (ex.: Steam).
    """
    xdotool = shutil.which("xdotool")
    if not xdotool:
        return
    try:
        subprocess.Popen(
            ["sh", "-c", 'sleep 0.35; exec "$@"', "sh", xdotool, "windowactivate", str(window_id)],
            start_new_session=True, stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        LOG.debug("Could not schedule the reactivation of window %s", window_id)
