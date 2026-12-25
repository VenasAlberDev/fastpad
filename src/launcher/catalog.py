"""Programas instalados no formato do menu rápido: comando, categorias e o que já está lá. Sem GTK e sem ler arquivos.

Quem lê o menu do sistema é `ui/common/installed_programs.py`; aqui ficam as regras.
"""
from __future__ import annotations

import shlex
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache

from i18n import _
from launcher.process_identity import application_identity
from launcher.rules import build_launch_argv

ALL = ""                                    # id da categoria com todos os programas
OTHER = "Other"
LAST = ("administration", "preferences")    # no menu do Mint, estas duas ficam depois das demais
FILE_CODES = tuple("fFuUdDnNvm")            # arquivos a abrir, e os que o padrão aposentou
FLATPAK_FILE_MARKS = ("@@", "@@u")          # delimitam, no comando de um Flatpak, onde entrariam os arquivos
TERMINAL = ("x-terminal-emulator", "-e")


@dataclass(eq=False)
class Program:
    """Um programa instalado. `app` é ele no formato de `applications`; `icon`, o que o leitor do menu trouxe."""
    id: str
    app: dict
    icon: object = None
    shared: bool = False        # outro programa tem os mesmos processos: não dá para saber se é este que está aberto

    @property
    def name(self):
        return self.app["name"]


@dataclass(eq=False)
class Category:
    id: str
    name: str
    icon: object = None         # nome no tema ou GIcon
    programs: list = field(default_factory=list)


def _expand_field_codes(token, values):
    """O token sem os códigos de arquivo do .desktop (%U, %f...) e com os de `values` trocados; `%%` é um `%` de verdade."""
    result, index = "", 0
    while index < len(token):
        if token[index] == "%" and index + 1 < len(token):
            following = token[index + 1]
            if following in values or following in FILE_CODES:
                result += values.get(following, "")
                index += 2
                continue
        result += token[index]
        index += 1
    return result


def command_from_desktop(command_line, terminal=False, folder="", *, name="", icon="", path="", split=shlex.split):
    """A linha `Exec` de um .desktop como comando do menu rápido, ou "" se ela não serve.

    `terminal`: abre dentro do terminal do sistema. `folder`: pasta em que o programa espera começar. `name`, `icon` e
    `path` (o próprio .desktop): o que entra em %c, %i e %k. `split`: separa a linha em argumentos; ValueError se não der.
    """
    try:
        raw = split(str(command_line or ""))
    except ValueError:
        return ""
    values = {"%": "%", "c": name, "k": path, "i": icon}
    tokens = []
    for token in raw:
        if token == "%i":
            tokens += ["--icon", icon] if icon else []
        elif token not in FLATPAK_FILE_MARKS and ((clean := _expand_field_codes(token, values)) or not token):
            tokens.append(clean)
    if not tokens:
        return ""
    if folder:
        # Numa opção só ("--chdir=X"), para `system.processes` continuar achando o programa depois do `env`.
        rest = tokens[1:] if tokens[0].rsplit("/", 1)[-1] == "env" else tokens
        tokens = ["env", f"--chdir={folder}", *rest]
    if terminal:
        tokens = [*TERMINAL, *tokens]
    return shlex.join(tokens)


def quick_menu_app(name, command):
    """O programa no formato de `applications`; o resto dos campos é preenchido por `config/schema.py`."""
    return {"name": str(name).strip(), "command": command, "arguments": "", "icon": ""}


def mark_shared(programs):
    """Marca os que têm os mesmos processos de outro (LibreOffice, módulos das Configurações do sistema, Wine)."""
    identities = [application_identity(program.app) for program in programs]
    repeated = Counter(identities)
    for program, identity in zip(programs, identities):
        program.shared = identity is None or repeated[identity] > 1


def arrange(categories, programs, sort_key=str.casefold):
    """As categorias como a tela as mostra: todos os programas, depois as do sistema, na ordem do menu do Mint.

    O que não está em nenhuma (jogos do Wine, por exemplo) vai para "Outros", que o menu do Mint também tem.

    `sort_key`: ordem alfabética do idioma. Categoria sem programa não aparece.
    """
    by_name = lambda item: sort_key(item.name)  # noqa: E731
    programs = sorted(programs, key=by_name)
    if not programs:
        return []
    placed = {program.id for category in categories for program in category.programs}
    left = [program for program in programs if program.id not in placed]
    if left and any(category.programs for category in categories):
        other = next((category for category in categories if category.id == OTHER), None)
        if other is None:
            categories = [*categories, other := Category(OTHER, _("Others"), "applications-other")]
        other.programs.extend(left)
    shown = [category for category in categories if category.programs]
    shown.sort(key=lambda category: (category.id.lower() in LAST, by_name(category)))
    for category in shown:
        category.programs.sort(key=by_name)
    return [Category(ALL, _("All applications"), "view-app-grid-symbolic", programs), *shown]


# Sem o menu do Cinnamon: categoria do sistema (freedesktop.org) -> a nossa, com o nome e o ícone.
def fallback_categories():
    return (
        (("Utility",), Category("Accessories", _("Accessories"), "applications-accessories")),
        (("Development",), Category("Development", _("Development"), "applications-development")),
        (("Education", "Science"), Category("Education", _("Education"), "applications-education")),
        (("Game",), Category("Games", _("Games"), "applications-games")),
        (("Graphics",), Category("Graphics", _("Graphics"), "applications-graphics")),
        (("Network",), Category("Internet", _("Internet"), "applications-internet")),
        (("AudioVideo", "Audio", "Video"), Category("Multimedia", _("Multimedia"), "applications-multimedia")),
        (("Office",), Category("Office", _("Office"), "applications-office")),
        (("Settings",), Category("Preferences", _("Preferences"), "preferences-desktop")),
        (("System",), Category("Administration", _("Administration"), "preferences-system")),
    )


def group_by_declared(programs_with_categories):
    """Agrupa pelo que cada programa declara: [(programa, "Network;WebBrowser;")]."""
    table = fallback_categories()
    for program, declared in programs_with_categories:
        names = set(str(declared or "").split(";"))
        for keys, category in table:
            if names.intersection(keys):
                category.programs.append(program)
    return [category for _keys, category in table]


def _argv(app):
    argv = _split(str(app.get("command") or ""), str(app.get("arguments") or ""))
    return None if argv is None else list(argv)


@lru_cache(maxsize=2048)
def _split(command, arguments):
    """Guardado, como em `process_identity.application_identity`: cada passo na lista compara com todo o menu rápido."""
    try:
        return tuple(build_launch_argv(command, arguments))
    except ValueError:
        return None


def _own_arguments(app, identity):
    """Os argumentos que vão para o programa: os que vêm depois dele no comando."""
    argv = _argv(app) or []
    names = [token if identity[0] == "flatpak" else token.rsplit("/", 1)[-1].casefold() for token in argv]
    program = identity[1] if identity[0] == "flatpak" else identity[0]
    return [token for token in argv[names.index(program) + 1:] if token not in FLATPAK_FILE_MARKS] if program in names else argv


def _similar_names(one, other):
    one, other = ("".join(filter(str.isalnum, str(name or "").casefold())) for name in (one, other))
    return bool(one and other) and (one in other or other in one)


def quick_menu_entry(program, apps):
    """O item de `apps` que é o programa, ou None. O de comando igual vem antes.

    Com outros argumentos, só se o nome também parecer: "Steam Big Picture" é o Steam, mas "YouTube TV", um site aberto
    pelo Firefox, não é o Firefox.
    """
    argv = _argv(program.app)
    same = next((app for app in apps if _argv(app) == argv), None)
    if same is not None or program.shared:
        return same
    identity = application_identity(program.app)
    if identity is None:
        return None
    arguments = _own_arguments(program.app, identity)
    return next((app for app in apps if application_identity(app) == identity and (
        _own_arguments(app, identity) == arguments or _similar_names(app.get("name"), program.name))), None)


def in_quick_menu(program, apps):
    return quick_menu_entry(program, apps) is not None


def remove_from_quick_menu(config, entry):
    """Tira de `applications` o item `entry`; False se ele já não está lá. A opção inicial se ajusta em `config/schema.py`."""
    apps = config.get("applications", [])
    key = lambda app: (app.get("name"), _argv(app))  # noqa: E731
    index = next((index for index, app in enumerate(apps) if key(app) == key(entry)), None)
    if index is None:
        return False
    del apps[index]
    return True


def add_to_quick_menu(config, app):
    """Acrescenta `app` ao fim de `applications` de `config` e devolve o nome com que ele ficou.

    A opção inicial é guardada pelo nome, então ele não pode repetir. Único caminho para adicionar pelo Launcher.
    """
    apps = config.setdefault("applications", [])
    names = {item.get("name") for item in apps}
    name, number = app["name"], 2
    while name in names:
        name, number = f"{app['name']} ({number})", number + 1
    apps.append({**app, "name": name})
    return name
