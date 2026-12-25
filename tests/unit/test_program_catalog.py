"""Programas do menu do sistema no formato do menu rápido (`launcher/catalog.py`)."""
import pytest

from config import schema
from launcher import catalog
from launcher.rules import build_launch_argv
from launcher.process_identity import application_identity


def program(key, name, command, shared=False):
    return catalog.Program(key, catalog.quick_menu_app(name, command), shared=shared)


@pytest.mark.parametrize("line, argv", [
    ("firefox %u", ["firefox"]),
    ("vlc --started-from-file %U", ["vlc", "--started-from-file"]),
    ("app --taxa=50%% %F", ["app", "--taxa=50%"]),
    ('"/opt/Meu App/bin" %f', ["/opt/Meu App/bin"]),
    ("env GDK_BACKEND=x11 uget-gtk %u", ["env", "GDK_BACKEND=x11", "uget-gtk"]),
    ('env WINEPREFIX="/home/x/.wine" wine-stable C:\\\\\\\\Jogos\\\\\\\\Um\\ Jogo.lnk',
     ["env", "WINEPREFIX=/home/x/.wine", "wine-stable", "C:\\\\Jogos\\\\Um Jogo.lnk"]),
    ("/usr/bin/flatpak run --branch=stable --command=a --file-forwarding org.x.A @@u %U @@",
     ["/usr/bin/flatpak", "run", "--branch=stable", "--command=a", "--file-forwarding", "org.x.A"]),
    ('app ""', ["app", ""]),
])
def test_command_runs_the_same_program_without_the_file_codes(line, argv):
    assert build_launch_argv(catalog.command_from_desktop(line)) == argv


@pytest.mark.parametrize("line", ["", None, "%U", 'app "sem fim'])
def test_unusable_command_is_left_out(line):
    assert catalog.command_from_desktop(line) == ""


def test_name_icon_and_file_of_the_program_go_into_the_command():
    """%c, %i e %k não são arquivos a abrir: o menu do sistema põe ali o nome, o ícone e o caminho do .desktop."""
    line = "app %i -caption %c --menu=%k --fullscreen %U"
    command = catalog.command_from_desktop(line, name="Meu App", icon="meu-app", path="/a b/x.desktop")
    assert build_launch_argv(command) == ["app", "--icon", "meu-app", "-caption", "Meu App", "--menu=/a b/x.desktop", "--fullscreen"]
    assert build_launch_argv(catalog.command_from_desktop("app %i %k")) == ["app"]


def test_terminal_and_folder():
    assert build_launch_argv(catalog.command_from_desktop("htop", terminal=True)) == ["x-terminal-emulator", "-e", "htop"]
    command = catalog.command_from_desktop("env A=1 jogo %U", folder="/mnt/Meus Jogos")
    assert build_launch_argv(command) == ["env", "--chdir=/mnt/Meus Jogos", "A=1", "jogo"]
    assert application_identity({"command": command}) == application_identity({"command": "jogo"})
    assert build_launch_argv(catalog.command_from_desktop("jogo", folder="/a")) == ["env", "--chdir=/a", "jogo"]


def test_programs_with_the_same_processes_are_marked():
    writer, calc = program("w", "Writer", "libreoffice --writer"), program("c", "Calc", "libreoffice --calc")
    firefox = program("f", "Firefox", "firefox")
    catalog.mark_shared([writer, calc, firefox])
    assert [writer.shared, calc.shared, firefox.shared] == [True, True, False]


def test_categories_follow_the_mint_menu():
    a, b, loose = program("a", "Beta", "a"), program("b", "alfa", "b"), program("l", "Solto", "l")
    categories = [catalog.Category("Administration", "Administração", None, [a]), catalog.Category("Games", "Jogos", None, [a, b]),
                  catalog.Category("Office", "Escritório"), catalog.Category("Graphics", "Gráficos", None, [b])]
    shown = catalog.arrange(categories, [a, b, loose])
    assert [each.id for each in shown] == [catalog.ALL, "Graphics", "Games", catalog.OTHER, "Administration"]
    assert [each.name for each in shown[0].programs] == ["alfa", "Beta", "Solto"]
    assert [each.name for each in shown[2].programs] == ["alfa", "Beta"]        # em duas categorias, como no menu
    assert [each.name for each in shown[3].programs] == ["Solto"]
    mint_other = catalog.Category(catalog.OTHER, "Outros", None, [a])
    assert catalog.arrange([mint_other], [a, loose])[1:] == [mint_other] and mint_other.programs == [a, loose]
    assert catalog.arrange(categories, []) == []


def test_without_the_mint_menu_the_declared_categories_are_used():
    web, game = program("w", "Web", "w"), program("g", "Jogo", "g")
    grouped = {each.id: each.programs for each in catalog.group_by_declared(
        [(web, "Network;WebBrowser;"), (game, "Game;Education;"), (program("n", "Nada", "n"), None)])}
    assert grouped["Internet"] == [web] and grouped["Games"] == [game] and grouped["Education"] == [game]
    assert not grouped["Office"]


def test_what_is_already_in_the_quick_menu():
    apps = [{"name": "Steam Big Picture", "command": "steam", "arguments": "-bigpicture"}, {"command": "libreoffice", "arguments": "--calc"}]
    assert catalog.in_quick_menu(program("s", "Steam", "/usr/bin/steam"), apps)
    assert catalog.in_quick_menu(program("c", "Calc", "libreoffice --calc", shared=True), apps)
    assert not catalog.in_quick_menu(program("w", "Writer", "libreoffice --writer", shared=True), apps)
    assert not catalog.in_quick_menu(program("f", "Firefox", "firefox"), apps)


def test_the_card_of_a_program_is_the_one_with_the_same_command():
    big, plain = {"name": "Steam Big Picture", "command": "steam", "arguments": "-bigpicture"}, {"name": "Steam", "command": "steam"}
    steam = program("s", "Steam", "steam")
    assert catalog.quick_menu_entry(steam, [big, plain]) is plain
    assert catalog.quick_menu_entry(steam, [big]) is big
    assert catalog.quick_menu_entry(steam, []) is None


def test_a_card_of_another_thing_in_the_same_program_is_not_its_card():
    """Um site em tela cheia no Firefox não é o Firefox: Y o retiraria, e o Firefox nunca poderia ser adicionado."""
    site = {"name": "YouTube TV", "command": "firefox", "arguments": "--kiosk https://youtube.com/tv"}
    firefox = program("f", "Firefox", "firefox")
    assert catalog.quick_menu_entry(firefox, [site]) is None
    renamed = {"name": "Navegador", "command": "/usr/bin/firefox"}
    assert catalog.quick_menu_entry(firefox, [site, renamed]) is renamed, "mesmos argumentos, outro nome"
    flatpak = program("h", "Heroic", "/usr/bin/flatpak run --branch=stable --command=h com.x.Heroic")
    mine = {"name": "Jogos", "command": "flatpak run com.x.Heroic"}
    assert catalog.quick_menu_entry(flatpak, [mine]) is mine, "as opções do flatpak não contam"


def test_removing_takes_out_only_that_card():
    apps = [{"name": "Steam", "command": "steam"}, {"name": "Steam", "command": "outro"}]
    config = {"applications": list(apps)}
    assert catalog.remove_from_quick_menu(config, apps[1]) and config["applications"] == [apps[0]]
    assert not catalog.remove_from_quick_menu(config, apps[1]), "as configurações já o tiraram"
    assert config["applications"] == [apps[0]]


def test_adding_keeps_the_rest_and_never_repeats_a_name():
    config = schema.normalize({"config_version": schema.CONFIG_VERSION, "applications": [{"name": "Firefox", "command": "x"}]})
    app = catalog.quick_menu_app("Firefox", "firefox")
    assert catalog.add_to_quick_menu(config, app) == "Firefox (2)"
    assert catalog.add_to_quick_menu(config, app) == "Firefox (3)"
    saved = schema.normalize(config)
    assert [item["name"] for item in saved["applications"]] == ["Firefox", "Firefox (2)", "Firefox (3)"]
    assert saved["default_application"] == "Firefox" and app["name"] == "Firefox"


def test_walking_the_list_does_not_read_the_quick_menu_commands_again(monkeypatch):
    apps = [{"name": f"App {n}", "command": f"/opt/cache/app{n}", "arguments": "--x"} for n in range(5)]
    program = catalog.Program("p", catalog.quick_menu_app("Outro", "/opt/cache/outro"))
    assert not catalog.in_quick_menu(program, apps)
    monkeypatch.setattr(catalog, "build_launch_argv", lambda *_args: pytest.fail("leu o comando de novo"))
    assert not catalog.in_quick_menu(program, apps)
