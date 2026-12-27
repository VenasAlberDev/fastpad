"""Regras de dependência da arquitetura 1.0, conferidas por AST.

Aplicadas a todo o `src/`, cujos módulos são importados direto (`from input.gamepad import ...`). O
verificador é provado contra uma árvore sintética com violações conhecidas.

Camadas (pelo caminho dentro de `src/`):
1. regras puras (`input/`, `config/schema.py`, `devices/bluetooth/rules.py`, `system/displays/rules.py`,
   `system/displays/automation_rules.py`, `system/usage/rules.py`, `system/usage/program_rules.py` e, em `launcher/`, os de `LAYERS`): sem
   `gi`, `evdev`, `pyudev`, `dbus`, `subprocess`, `fcntl` e sem tocar arquivos;
2. integração com o sistema (`devices/`, `system/`, `config/store.py`, `launcher/app_actions.py`): sem `gi`;
3. interface (`ui/`): sem `subprocess` e sem gravar arquivos; acima dela, só o serviço (`launcher/monitor.py`);
   nenhuma camada importa uma de cima, e todo módulo de `launcher/` tem camada;
4. pontos de entrada (`monitor_main.py`, `config_main.py`, `login_main.py`, `lock_main.py`): nenhum módulo os importa;
5. `ui/launcher` não importa `ui/config` e vice-versa; `ui/components` não importa nenhum dos dois;
6. só `ui/components` cria ou herda os itens de tela do GTK (`COMPONENT_WIDGETS`): as telas usam os componentes;
7. ninguém importa os nomes antigos dos programas; na raiz de `src/` só ficam os módulos de `ROOT_MODULES`;
8. GTK e GDK só entram por `ui/gtk.py`, que fixa a versão 3 antes do import (beta.13: antes, texto procurado no código);
9. um módulo (pasta) de `modules/` só importa a si mesmo, `paths` e, se é de TV, o contrato (`modules/tv_contract.py`), que não importa nada
   do FastPad; de fora, só se importa a porta dele (`modules.<nome>`), e a de um módulo de TV, só `modules/tvs.py`.
"""
from __future__ import annotations

import ast
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "src"

PURE_MODULES = ("config.schema", "launcher.rules", "devices.bluetooth.rules", "system.displays.rules",
                "system.displays.automation_rules")
CONTRACT, CHOOSER = "modules.tv_contract", "modules.tvs"
PURE_FORBIDDEN = {"gi", "evdev", "pyudev", "dbus", "subprocess", "fcntl"}
FILE_READ_WRITE = {"read_text", "write_text", "read_bytes", "write_bytes", "mkdir", "unlink",
                   "rmdir", "touch", "rename"}
FILE_WRITE = {"write_text", "write_bytes", "mkdir", "unlink", "rmdir", "touch", "rename"}
# Nomes dos programas até a 1.0.0-beta.5: não voltam.
LOOSE_MODULES = {"controller_launcher", "config_gui"}
ENTRY_POINTS = {"monitor_main", "config_main", "login_main", "lock_main"}
ROOT_MODULES = ENTRY_POINTS | {"app_info", "diagnostics", "i18n", "logging_setup", "paths"}

COMPONENT_WIDGETS = {"Button", "ToggleButton", "CheckButton", "RadioButton", "MenuButton", "Entry", "SearchEntry",
                     "TreeView", "ComboBox", "ComboBoxText", "Dialog", "MessageDialog", "Switch", "Scale"}


def module_name(path: Path, package_dir: Path) -> str:
    rel = path.relative_to(package_dir).with_suffix("")
    parts = list(rel.parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts)


# De baixo para cima. Vale o caminho mais específico; módulo novo de `launcher/` entra aqui.
ORDER = ("pure", "system", "ui", "service")
LAYERS = {
    "input": "pure", "config.schema": "pure", "devices.bluetooth.rules": "pure", "system.displays.rules": "pure", "system.displays.automation_rules": "pure",
    "system.usage.rules": "pure", "system.usage.program_rules": "pure",
    "launcher.rules": "pure", "launcher.window_rules": "pure", "launcher.tabs": "pure", "launcher.categories": "pure",
    "launcher.catalog": "pure", "launcher.process_identity": "pure", "launcher.errors": "pure",
    "devices": "system", "system": "system", "config.store": "system", "launcher.app_actions": "system",
    "modules": "system",
    "ui": "ui",
    "launcher.monitor": "service",
}


def layer(name: str) -> str | None:
    """A camada de um módulo, ou de algo importado de dentro dele (`config.store.STORE`)."""
    parts = name.split(".")
    return next((LAYERS[prefix] for size in range(len(parts), 0, -1)
                 if (prefix := ".".join(parts[:size])) in LAYERS), None)


def imported_modules(tree: ast.AST, module: str, is_package: bool) -> set[str]:
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = module.split(".")
                base = base if is_package else base[:-1]
                base = base[:len(base) - (node.level - 1)]
                prefix = ".".join(base + ([node.module] if node.module else []))
            else:
                prefix = node.module or ""
            names.add(prefix)
            names.update(f"{prefix}.{alias.name}" for alias in node.names)
    return names


def _top(name: str) -> str:
    return name.split(".", 1)[0]


def _file_calls(tree: ast.AST, attributes: set[str], write_only: bool) -> list[str]:
    found = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        if isinstance(func, ast.Attribute) and func.attr in attributes:
            found.append(f"{func.attr}() na linha {node.lineno}")
        elif isinstance(func, ast.Name) and func.id == "open":
            mode = node.args[1] if len(node.args) > 1 else next(
                (k.value for k in node.keywords if k.arg == "mode"), None)
            mode_text = mode.value if isinstance(mode, ast.Constant) and isinstance(mode.value, str) else "r"
            if not write_only or any(flag in mode_text for flag in "wax+"):
                found.append(f"open(..., {mode_text!r}) na linha {node.lineno}")
    return found


def raw_widgets(tree: ast.AST) -> list[str]:
    """Itens de tela criados (`Gtk.Button()`, `Gtk.Button.new_with_label()`, `Button()` importado do gi) ou herdados."""
    imported = {alias.asname or alias.name: alias.name for node in ast.walk(tree)
                if isinstance(node, ast.ImportFrom) and (node.module or "").startswith("gi.repository.Gtk")
                for alias in node.names}

    def widget(node):
        if isinstance(node, ast.Name):
            return imported.get(node.id)
        if not isinstance(node, ast.Attribute):
            return None
        if isinstance(node.value, ast.Name) and node.value.id == "Gtk":
            return node.attr
        return widget(node.value) if node.attr.startswith("new") else None
    found = []
    for node in ast.walk(tree):
        used = [node.func] if isinstance(node, ast.Call) else node.bases if isinstance(node, ast.ClassDef) else []
        found.extend(f"Gtk.{widget(each)} na linha {node.lineno}" for each in used if widget(each) in COMPONENT_WIDGETS)
    return found


def loose_gtk(tree: ast.AST) -> list[str]:
    """`from gi.repository import Gtk`/`Gdk` ou `gi.require_version` fora de `ui/gtk.py`."""
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module == "gi.repository":
            found.extend(f"importa {alias.name} sem passar por ui.gtk" for alias in node.names
                         if alias.name in ("Gtk", "Gdk"))
        elif isinstance(node, ast.ImportFrom) and (node.module or "").startswith(("gi.repository.Gtk", "gi.repository.Gdk.")):
            found.append(f"importa {node.module} sem passar por ui.gtk")
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "require_version":
            found.append("fixa versão do gi fora de ui.gtk")
    return found


def tv_modules(package_dir: Path) -> set[str]:
    """As pastas de `modules/` que importam o contrato de TV."""
    return {f"modules.{folder.name}" for folder in (package_dir / "modules").glob("*/") for path in folder.rglob("*.py")
            if CONTRACT in imported_modules(ast.parse(path.read_text(encoding="utf-8")), module_name(path, package_dir), path.name == "__init__.py")}


def module_boundary(module: str, imports: set[str], package_dir: Path, brands: set[str]) -> list[str]:
    """`modules/<nome>/` é separado: por dentro, não conhece o FastPad; por fora, só se vê a porta."""
    own = ".".join(module.split(".")[:2]) if module.startswith("modules.") else None
    if own and own != CONTRACT and not package_dir.joinpath(*own.split(".")).is_dir():
        own = None                           # um arquivo solto, como o que escolhe o módulo
    found = []
    if module != CHOOSER:
        found.extend(f"{module}: importa {name}, um módulo de TV, sem passar por {CHOOSER}"
                     for name in sorted(imports & brands) if name != own)
    for name in sorted(imports):
        parts = name.split(".")
        if name == "modules" or name == CONTRACT or name.startswith(CONTRACT + "."):
            continue
        if own is None or name != own and not name.startswith(own + "."):
            inside = package_dir.joinpath(*parts[:3])
            if parts[0] == "modules" and len(parts) > 2 and (inside.with_suffix(".py").is_file() or inside.is_dir()):
                found.append(f"{module}: importa {name}, de dentro de um módulo")
            elif own and ((package_dir / parts[0]).is_dir() or (package_dir / f"{parts[0]}.py").is_file()) and parts[0] != "paths":
                found.append(f"{module}: módulo importa {name}, do FastPad")
    return found


def violations(package_dir: Path) -> list[str]:
    problems: list[str] = []
    if not package_dir.is_dir():
        return problems
    brands = tv_modules(package_dir)
    for path in sorted(package_dir.rglob("*.py")):
        module = module_name(path, package_dir)
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        imports = imported_modules(tree, module, path.name == "__init__.py")
        kind = layer(module)
        tops = {_top(name) for name in imports}
        if kind == "pure":
            for name in sorted(tops & PURE_FORBIDDEN):
                problems.append(f"{module}: regra pura importa {name}")
            for call in _file_calls(tree, FILE_READ_WRITE, write_only=False):
                problems.append(f"{module}: regra pura toca arquivo ({call})")
        if kind is None and module.startswith("launcher."):
            problems.append(f"{module}: módulo de launcher/ sem camada em LAYERS")
        if kind is not None:
            above = ORDER[ORDER.index(kind) + 1:]
            higher = {name for name in imports if layer(name) in above}
            for name in sorted(name for name in higher if not any(name.startswith(each + ".") for each in higher)):
                problems.append(f"{module}: {kind} importa {name}, de uma camada acima")
        problems.extend(module_boundary(module, imports, package_dir, brands))
        if kind == "system" and "gi" in tops:
            problems.append(f"{module}: integração com o sistema importa gi")
        if kind == "ui":
            if "subprocess" in tops:
                problems.append(f"{module}: interface abre subprocesso diretamente")
            for call in _file_calls(tree, FILE_WRITE, write_only=True):
                problems.append(f"{module}: interface grava arquivo ({call})")
            if not module.startswith("ui.components"):
                problems.extend(f"{module}: usa {each}, e não o componente" for each in raw_widgets(tree))
        if module != "ui.gtk":
            problems.extend(f"{module}: {each}" for each in loose_gtk(tree))
        for name in sorted(tops & LOOSE_MODULES):
            problems.append(f"{module}: importa o nome antigo {name}")
        for entry in sorted(ENTRY_POINTS):
            if module != entry and any(name == entry or name.startswith(entry + ".") for name in imports):
                problems.append(f"{module}: importa o ponto de entrada {entry}")
        for own, other in (("ui.launcher", "ui.config"), ("ui.config", "ui.launcher"),
                           ("ui.components", "ui.config"), ("ui.components", "ui.launcher")):
            if (module == own or module.startswith(own + ".")) and any(
                    name == other or name.startswith(other + ".") for name in imports):
                problems.append(f"{module}: {own} importa {other}")
    return problems


def test_src_segue_as_regras_de_dependencia():
    assert len(list(PACKAGE_DIR.rglob("*.py"))) > 5      # não passar por falta de módulos
    assert violations(PACKAGE_DIR) == []


def test_na_raiz_de_src_so_os_modulos_previstos():
    assert {path.stem for path in PACKAGE_DIR.glob("*.py")} == ROOT_MODULES


# --- o verificador funciona (pacote sintético) -----------------------------------------------------
def build(tmp_path: Path, files: dict[str, str]) -> Path:
    package_dir = tmp_path / "src"
    for rel, source in files.items():
        path = package_dir / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(textwrap.dedent(source), encoding="utf-8")
    return package_dir


def test_verificador_aceita_um_pacote_que_segue_as_regras(tmp_path):
    package_dir = build(tmp_path, {
        "input/latch.py": "import math\nfrom config import schema\n",
        "config/schema.py": "import json\n",
        "devices/bluetooth/rules.py": "from dataclasses import dataclass\n",
        "config/store.py": "import fcntl\nfrom pathlib import Path\nPath('x').write_text('y')\n",
        "devices/reader.py": "import evdev, pyudev, subprocess\nfrom devices.bluetooth import rules\n",
        "launcher/catalog.py": "from launcher.rules import x\nfrom input import latch\n",
        "launcher/app_actions.py": "import subprocess\nfrom system import power\nfrom launcher import catalog\n",
        "launcher/monitor.py": "from ui.launcher.window import x\nfrom launcher import app_actions\n",
        "ui/gtk.py": "import gi\ngi.require_version('Gtk', '3.0')\nfrom gi.repository import Gdk, Gtk\n",
        "ui/common/style.py": "from ..gtk import Gtk\nfrom gi.repository import GdkX11, Gio\n",
        "ui/components/button.py": "from ..common import style\nclass Button(Gtk.Button): pass\n",
        "ui/config/form.py": "from ..components.button import Button\nButton()\nisinstance(1, Gtk.Button)\nGtk.Label()\n",
        "ui/launcher/window.py": "from ui.gtk import Gtk\nfrom ..common import style\n"
                                 "from config import store\nopen('x').read()\n",
        "monitor_main.py": "from ui.launcher import window\nfrom devices import reader\n",
        "modules/tv/__init__.py": "from .wire import Wire\nimport paths\n",
        "modules/tv/wire.py": "import socket\nfrom modules.tv import Wire\n",
        "system/tv.py": "from modules.tv import Wire\nfrom modules import tv\n",
        "modules/tv_contract.py": "from abc import ABC\n",
        "modules/acme/__init__.py": "from .wire import Wire\n",
        "modules/acme/wire.py": "from ..tv_contract import Session\nfrom modules.tv_contract import Look\nimport paths\n",
        "modules/tvs.py": "from . import acme\nfrom .tv_contract import Session\n",
        "system/tv2.py": "from modules import tvs\nfrom modules.tv_contract import Look\n",
    })
    assert violations(package_dir) == []


def test_verificador_acusa_cada_regra_quebrada(tmp_path):
    package_dir = build(tmp_path, {
        "input/latch.py": "import evdev\nfrom gi.repository import Gtk\nopen('x')\n",
        "launcher/rules.py": "import subprocess\nfrom pathlib import Path\nPath('x').read_text()\n",
        "config/schema.py": "import fcntl\n",
        "devices/bluetooth/rules.py": "import dbus\nPath('x').read_text()\n",
        "system/power.py": "import gi\nimport controller_launcher\n",
        "ui/config/editor.py": "import subprocess\nopen('x', 'w')\n"
                               "from ui.launcher import window\n",
        "ui/launcher/window.py": "from ..config import editor\nimport monitor_main\n",
        "ui/components/button.py": "from ..config import editor\nfrom ui.launcher import window\n",
        "ui/config/raw.py": "from gi.repository.Gtk import Entry\nclass Own(Gtk.Dialog): pass\nGtk.Button()\n"
                            "Gtk.CheckButton.new_with_label('x')\nEntry()\n",
        "ui/config/loose.py": "import gi\ngi.require_version('Gtk', '3.0')\nfrom gi.repository import Gdk\n",
        "monitor_main.py": "",
        "launcher/novo.py": "",
        "launcher/catalog.py": "import subprocess\nfrom system.processes import x\n",
        "launcher/tabs.py": "open('x')\n",
        "launcher/categories.py": "from config import store\n",
        "launcher/app_actions.py": "from gi.repository import Gio\nfrom launcher import monitor\n",
        "input/up.py": "from ui.common import theme\n",
        "devices/up.py": "import launcher.monitor\n",
        "ui/common/up.py": "from launcher.monitor import x\n",
        "modules/tv/__init__.py": "",
        "modules/tv/wire.py": "from system import power\n",
        "system/tv.py": "from modules.tv.wire import Wire\n",
        "system/tv2.py": "from modules.tv import wire\n",
        "modules/tv_contract.py": "import paths\nfrom system import power\nfrom . import acme\n",
        "modules/acme/__init__.py": "from ..tv_contract import Look\nfrom .. import tvs, tv\n",
        "modules/tvs.py": "from .acme.wire import Wire\n",
        "modules/acme/wire.py": "",
        "system/tv3.py": "from modules import acme\n",
        "ui/config/tv.py": "from modules.acme import Look\n",
    })
    found = "\n".join(violations(package_dir))
    for expected in (
        "input.latch: regra pura importa evdev",
        "input.latch: importa Gtk sem passar por ui.gtk",
        "ui.config.loose: importa Gdk sem passar por ui.gtk",
        "ui.config.loose: fixa versão do gi fora de ui.gtk",
        "input.latch: regra pura importa gi",
        "input.latch: regra pura toca arquivo (open(..., 'r')",
        "launcher.rules: regra pura importa subprocess",
        "launcher.rules: regra pura toca arquivo (read_text()",
        "config.schema: regra pura importa fcntl",
        "devices.bluetooth.rules: regra pura importa dbus",
        "devices.bluetooth.rules: regra pura toca arquivo (read_text()",
        "system.power: integração com o sistema importa gi",
        "system.power: importa o nome antigo controller_launcher",
        "ui.config.editor: interface abre subprocesso diretamente",
        "ui.config.editor: interface grava arquivo (open(..., 'w')",
        "ui.config.editor: ui.config importa ui.launcher",
        "ui.launcher.window: ui.launcher importa ui.config",
        "ui.components.button: ui.components importa ui.config",
        "ui.components.button: ui.components importa ui.launcher",
        "ui.launcher.window: importa o ponto de entrada monitor_main",
        "launcher.novo: módulo de launcher/ sem camada em LAYERS",
        "launcher.catalog: regra pura importa subprocess",
        "launcher.catalog: pure importa system.processes, de uma camada acima",
        "launcher.tabs: regra pura toca arquivo (open(..., 'r')",
        "launcher.categories: pure importa config.store, de uma camada acima",
        "launcher.app_actions: integração com o sistema importa gi",
        "launcher.app_actions: system importa launcher.monitor, de uma camada acima",
        "input.up: pure importa ui.common, de uma camada acima",
        "devices.up: system importa launcher.monitor, de uma camada acima",
        "ui.common.up: ui importa launcher.monitor, de uma camada acima",
        "modules.tv.wire: módulo importa system.power, do FastPad",
        "system.tv: importa modules.tv.wire, de dentro de um módulo",
        "system.tv2: importa modules.tv.wire, de dentro de um módulo",
        "modules.tv_contract: módulo importa system.power, do FastPad",
        "modules.tv_contract: importa modules.acme, um módulo de TV, sem passar por modules.tvs",
        "modules.acme: módulo importa modules.tvs, do FastPad",
        "modules.acme: módulo importa modules.tv, do FastPad",
        "modules.tvs: importa modules.acme.wire, de dentro de um módulo",
        "system.tv3: importa modules.acme, um módulo de TV, sem passar por modules.tvs",
        "ui.config.tv: importa modules.acme, um módulo de TV, sem passar por modules.tvs",
        "ui.config.raw: usa Gtk.Dialog na linha 2, e não o componente",
        "ui.config.raw: usa Gtk.Button na linha 3, e não o componente",
        "ui.config.raw: usa Gtk.CheckButton na linha 4, e não o componente",
        "ui.config.raw: usa Gtk.Entry na linha 5, e não o componente",
    ):
        assert expected in found, f"faltou: {expected}\nachados:\n{found}"


def test_ui_gtk_carrega_gtk_e_gdk_3():
    """Comportamento do `ui/gtk.py` num processo limpo: GDK e GTK 3, mesmo sem tela."""
    import subprocess
    import sys
    code = ("import gi, ui.gtk as g; print(g.Gtk.get_major_version(), gi.get_required_version('Gdk'), "
            "gi.get_required_version('Gtk'))")
    out = subprocess.run([sys.executable, "-c", code], cwd=PACKAGE_DIR, capture_output=True, text=True,
                         env={"PATH": "/usr/bin:/bin", "PYTHONPATH": str(PACKAGE_DIR)}, timeout=60)
    assert out.stdout.split() == ["3", "3.0", "3.0"], out.stderr
