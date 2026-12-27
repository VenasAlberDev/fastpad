"""Quais testes rodar para uma mudança: os perfis `affected`, `task` e `full` do `tools/run-tests.py`.

- `full`: todos (o padrão).
- `task`: todos os testes sem tela e os de tela das áreas tocadas.
- `affected`: os testes sem tela ligados ao que mudou (pelos imports, pelo nome do arquivo citado no teste) e os de
  tela das áreas tocadas.

Na dúvida, amplia: arquivo sem área, a infraestrutura dos testes ou um arquivo que nenhum teste cita levam à suíte
completa. Mudança num documento em uso (`LIVE_DOCS`) roda o teste dos links (e o das contas dos problemas, nas pastas dele); o resto de `docs/`
(ou um `.md` que nenhum teste cita) não roda nada.
A área de um teste de tela é a pasta dele (`tests/gui/<área>/`); a de um arquivo de `src/` vem de `SRC_AREAS`.
"""
from __future__ import annotations

import ast
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / "tests"
SRC = ROOT / "src"
GUI_DIRS = ("gui", "hardware")
GUI_AREAS = ("launcher", "config", "remap", "common", "login", "tools")
ALL = GUI_AREAS

# Área (pastas de tests/gui/) de cada arquivo de src/: o primeiro prefixo que casar vale. Peça compartilhada pelas
# duas telas leva a todas. Sem prefixo, o arquivo não tem área e a mudança nele roda a suíte completa
# (tests/system/test_select_tests.py confere que todo arquivo de src/ tem uma).
SRC_AREAS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("src/ui/launcher/", ("launcher", "common")),
    ("src/ui/config/", ("config", "remap", "common")),
    ("src/ui/login/", ("login",)),
    ("src/login_main.py", ("login",)),
    ("src/lock_main.py", ("login",)),
    ("src/ui/drawing/", ("config", "remap", "common")),
    ("src/ui/", ALL),                      # componentes, ui/common, gtk.py, hints.py: as duas telas
    ("src/resources/", ALL),
    ("src/launcher/", ALL),
    ("src/monitor_main.py", ALL),
    ("src/config_main.py", ("config", "remap", "common")),
    ("src/diagnostics.py", ()),             # só o --check, sem tela
    ("src/config/", ALL),
    ("src/devices/", ALL),
    ("src/input/", ALL),
    ("src/system/", ALL),
    ("src/modules/", ALL),
    ("src/paths.py", ALL),
    ("src/i18n.py", ALL),
    ("src/app_info.py", ALL),
    ("src/logging_setup.py", ALL),
)
# Mudança aqui muda o próprio jeito de testar: suíte completa.
# Conferem todo o src/ (camadas, nomes indefinidos, todo módulo no pacote e no mapa da arquitetura): rodam a cada mudança num .py dele.
WHOLE_SRC_TESTS = ("test_dependency_rules.py", "test_undefined_names.py", "test_packaging_modules.py",
                   "test_docs_links.py")
# As traduções também: os testes de tela conferem o texto em português (tests/conftest.py, item 5).
INFRASTRUCTURE = ("tests/conftest.py", "tests/support/", "pytest.ini", "tools/run-tests.py",
                  "tools/select_tests.py", "tools/run-limited.py", "tools/translations.py", "po/")
NOTHING = ("docs/",)
# Documentos em uso, públicos e internos: o teste confere os links (rápido, sem tela).
LIVE_DOCS = ("docs/architecture/", "docs/testing/", "docs/user/", "docs/features/", "docs/guidelines/",
             "docs/working/", "docs/todo/", "docs/problems/", "docs/README", "docs/versions/TEMPLATE", "README",
             "CHANGELOG", "CONTRIBUTING", "dev/README", "CLAUDE", "AGENTS", ".agents/skills/")
DOCS_TEST = TESTS / "system" / "test_docs_links.py"
# As contas dos problemas, a tabela de assuntos e as tarefas delas; o teste é interno e falta na árvore pública.
PROBLEM_DOCS = ("docs/problems/", "docs/todo/", "docs/architecture/overview.md")
PROBLEMS_TEST = "test_problem_guard.py"


def src_areas(path: str) -> tuple[str, ...] | None:
    """As áreas de um arquivo de src/ (None se nenhum prefixo casar)."""
    for prefix, areas in SRC_AREAS:
        if path == prefix or (prefix.endswith("/") and path.startswith(prefix)):
            return areas
    return None


def module_name(path: str) -> str | None:
    """`src/devices/hotplug.py` -> `devices.hotplug`; `src/ui/__init__.py` -> `ui`."""
    if not (path.startswith("src/") and path.endswith(".py")):
        return None
    parts = list(Path(path[4:-3]).parts)
    if parts[-1] == "__init__":
        parts.pop()
    return ".".join(parts) or None


def imported_modules(source: str, module: str = "", is_package: bool = False) -> set[str]:
    """Módulos que o código importa, com os pais (`from ui.config import window` dá `ui`, `ui.config` e
    `ui.config.window`; o último só vale se existir, o que quem chama confere).

    `module` é o nome de quem importa (`ui.common.pointer`): com ele, `from ..gtk import Gtk` vira `ui.gtk`.
    `is_package` diz se ele é um `__init__.py`, em que `.` é o próprio pacote."""
    found: set[str] = set()
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return found
    package = module.split(".") if is_package else module.split(".")[:-1]
    for node in ast.walk(tree):
        names: list[str] = []
        if isinstance(node, ast.Import):
            names = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level and node.module:
            names = [node.module] + [f"{node.module}.{alias.name}" for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level and module and node.level <= len(package) + 1:
            base = ".".join(package[:len(package) - node.level + 1] + ([node.module] if node.module else []))
            names = ([base] if base else []) + [f"{base}.{alias.name}".lstrip(".") for alias in node.names]
        for name in names:
            parts = name.split(".")
            found.update(".".join(parts[:n]) for n in range(1, len(parts) + 1))
    return found


def src_modules() -> dict[str, Path]:
    modules = {}
    for path in SRC.rglob("*.py"):
        name = module_name(str(path.relative_to(ROOT)))
        if name:
            modules[name] = path
    return modules


def closure(start: set[str], graph: dict[str, set[str]]) -> set[str]:
    seen, todo = set(), list(start)
    while todo:
        name = todo.pop()
        if name not in seen:
            seen.add(name)
            todo.extend(graph.get(name, ()))
    return seen


def test_files() -> list[Path]:
    return sorted(TESTS.rglob("test_*.py"))


def is_gui(path: Path) -> bool:
    return path.relative_to(TESTS).parts[0] in GUI_DIRS


def gui_area(path: Path) -> str:
    """A área de um teste de tela: a pasta dentro de tests/gui/ ("hardware" para os de tests/hardware/)."""
    parts = path.relative_to(TESTS).parts
    return parts[1] if parts[0] == "gui" else parts[0]


@dataclass
class Selection:
    profile: str
    full: bool = False
    no_gui: set[Path] = field(default_factory=set)
    areas: set[str] = field(default_factory=set)
    gui: set[Path] = field(default_factory=set)
    reasons: list[str] = field(default_factory=list)


class Index:
    """O que cada teste importa (com os auxiliares e outros testes que ele importa) e o texto dele."""

    def __init__(self):
        self.modules = src_modules()
        # com os nomes que não existem mais: um módulo apagado ainda seleciona quem o importa
        self.graph = {name: imported_modules(path.read_text(encoding="utf-8"), name, path.name == "__init__.py")
                      for name, path in self.modules.items()}
        local = {path.stem: path for path in [*TESTS.rglob("*.py")]}
        self.texts: dict[Path, str] = {}
        self.reach: dict[Path, set[str]] = {}
        self.local_imports: dict[Path, set[str]] = {}
        self.direct: dict[Path, set[str]] = {}
        for path in test_files():
            self.direct[path] = imported_modules(path.read_text(encoding="utf-8"))
            self.local_imports[path] = self.direct[path] & set(local)
            files = self._local_closure(path, local)
            self.texts[path] = "\n".join(p.read_text(encoding="utf-8") for p in files)
            direct = set().union(*(imported_modules(p.read_text(encoding="utf-8")) for p in files))
            self.reach[path] = closure(direct, self.graph)

    @staticmethod
    def _local_closure(path: Path, local: dict[str, Path]) -> list[Path]:
        """O arquivo e os módulos de tests/ que ele importa (auxiliares e outros testes), em cadeia."""
        seen: list[Path] = []
        todo = [path]
        while todo:
            current = todo.pop()
            if current in seen:
                continue
            seen.append(current)
            for name in imported_modules(current.read_text(encoding="utf-8")):
                if name in local:
                    todo.append(local[name])
        return seen

    def importers(self, module: str) -> set[Path]:
        return {path for path, reach in self.reach.items() if module in reach}

    def citing(self, needle: str) -> set[Path]:
        return {path for path, text in self.texts.items() if needle in text}


def select(changed: list[str], profile: str, index: Index | None = None) -> Selection:
    """Os testes de um perfil para os arquivos mudados (caminhos relativos à raiz do projeto)."""
    selection = Selection(profile)
    if profile == "full":
        selection.full = True
        selection.reasons.append("perfil full: todos os testes")
        return selection
    index = index or Index()
    tests = test_files()
    for path in sorted(set(changed)):
        if path.endswith(".md") and path.startswith(LIVE_DOCS):
            selection.no_gui.add(DOCS_TEST)
            if path.startswith(PROBLEM_DOCS):
                selection.no_gui |= {t for t in tests if t.name == PROBLEMS_TEST}
            selection.reasons.append(f"{path}: documento em uso, o teste dos links")
            if path.startswith(NOTHING):
                continue
        if path.startswith(NOTHING):
            selection.reasons.append(f"{path}: documentação, nenhum teste")
            continue
        if path.startswith(INFRASTRUCTURE) or path == "tests/conftest.py":
            selection.full = True
            selection.reasons.append(f"{path}: infraestrutura dos testes, suíte completa")
            continue
        if path.startswith("tests/"):
            test = ROOT / path
            if test.name.startswith("test_") and test.suffix == ".py":
                users = {t for t in tests if test.stem in index.local_imports.get(t, set())}
                for item in {test, *users} & set(tests):
                    (selection.gui if is_gui(item) else selection.no_gui).add(item)
                selection.reasons.append(f"{path}: o próprio teste" + (" e quem o importa" if users else ""))
                if not test.exists():
                    selection.reasons.append(f"{path}: apagado")
                continue
            if path.startswith("tests/data/"):
                cited = index.citing(Path(path).name)
                if cited:
                    for item in cited:
                        (selection.gui if is_gui(item) else selection.no_gui).add(item)
                    selection.reasons.append(f"{path}: os testes que o citam")
                    continue
            selection.full = True
            selection.reasons.append(f"{path}: arquivo de tests/ sem regra, suíte completa")
            continue
        if path.startswith("src/"):
            areas = src_areas(path)
            if areas is None:
                selection.full = True
                selection.reasons.append(f"{path}: sem área, suíte completa")
                continue
            module = module_name(path)
            if profile == "affected" and set(areas) == set(ALL):
                # peça das duas telas: rodar todas as áreas seria quase a suíte inteira. Aqui só os testes de tela
                # que a importam diretamente; o perfil task (ou o full) roda as áreas todas.
                selection.gui |= {t for t in tests if is_gui(t) and gui_area(t) != "hardware"
                                  and (module in index.direct[t] or path[4:] in index.texts[t])}
                selection.reasons.append(f"{path}: peça das duas telas; de tela, só os testes que a importam "
                                         "(as áreas todas ficam para o perfil task)")
            else:
                selection.areas.update(areas)
            related = set()
            if module:
                related |= {t for t in index.importers(module) if not is_gui(t)}
            # quem cita o arquivo pelo caminho
            related |= {t for t in index.citing(path[4:]) if not is_gui(t)}
            if path.endswith(".py"):
                related |= {t for t in tests if t.name in WHOLE_SRC_TESTS}
            selection.no_gui |= related
            selection.reasons.append(f"{path}: áreas {', '.join(areas) if areas else 'nenhuma (sem tela)'}")
            continue
        cited = {t for t in index.citing(path) | index.citing(Path(path).name)}
        if cited:
            for item in cited:
                (selection.gui if is_gui(item) else selection.no_gui).add(item)
            selection.reasons.append(f"{path}: os testes que o citam")
            continue
        if path.endswith(".md"):
            selection.reasons.append(f"{path}: texto que nenhum teste cita, nenhum teste")
            continue
        selection.full = True
        selection.reasons.append(f"{path}: nenhum teste o cita, suíte completa")
    if selection.full:
        return selection
    if profile == "task":
        selection.no_gui |= {t for t in tests if not is_gui(t)}
    selection.gui |= {t for t in tests if is_gui(t) and gui_area(t) in selection.areas}
    return selection


def changed_files(root: Path = ROOT, since: str | None = None) -> list[str]:
    """O que mudou no diretório de trabalho (com o índice e os arquivos novos) e, com `since`, desde esse commit.
    Renomeado conta pelos dois nomes; apagado também conta."""
    def git(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout

    names: set[str] = set()
    entries = git("status", "--porcelain=v1", "-z", "--untracked-files=all").split("\0")
    entries = iter(entries)
    for entry in entries:
        if not entry:
            continue
        status, path = entry[:2], entry[3:]
        names.add(path)
        if "R" in status or "C" in status:
            names.add(next(entries, ""))        # no -z, o nome antigo vem na entrada seguinte
    if since:
        names.update(git("diff", "--name-only", "--no-renames", f"{since}...HEAD").splitlines())
    return sorted(name for name in names if name)
