"""Categorias do menu rápido: formato gravado e quais aplicativos cada uma mostra."""
from config import schema
from launcher import categories

LAUNCHERS = {"id": "launchers", "name": "Launchers", "icon": "input-gaming"}
GAMES, VIDEOS = {"id": "g", "name": "Jogos", "icon": "alarm"}, {"id": "v", "name": "Vídeos", "icon": ""}


def app(name, **more):
    return {"name": name, "command": f"/bin/{name}", **more}


def test_configuracao_de_antes_das_categorias_fica_inteira_em_todos():
    old = {"config_version": 14, "applications": [app("a", shortcut_buttons=[310, 304]), app("b")],
           "default_application": "b"}
    data = schema.normalize(old)
    assert data["launcher_tabs"] == []
    assert [(each["name"], each["tab"]) for each in data["applications"]] == [("a", ""), ("b", "")]
    assert data["applications"][0]["shortcut_buttons"] == [310, 304] and data["default_application"] == "b"
    assert "launcher_tabs" not in old
    assert schema.normalize(data) == data
    assert [each.id for each in categories.categories_of(data)] == ["*"]


def test_configuracao_da_versao_de_teste_com_abas():
    """Nela, a primeira aba era a do programa, sem nome: vira "Launchers". A criada pelo usuário continua, mesmo vazia."""
    data = schema.normalize({"launcher_tabs": [{"id": "main", "name": "", "icon": ""}, {"id": "x", "name": "Teste", "icon": ""}],
                             "applications": [app("a", tab="main"), app("b", tab="main")]})
    assert data["launcher_tabs"] == [LAUNCHERS, {"id": "x", "name": "Teste", "icon": ""}]
    assert [each["tab"] for each in data["applications"]] == ["", ""]


def test_categorias_invalidas_ou_repetidas_saem_e_os_aplicativos_ficam():
    data = schema.normalize({
        "config_version": 15, "launcher_tabs": [GAMES, "x", {"name": "sem id"}, {**VIDEOS, "id": "g"}, VIDEOS],
        "applications": [app("a", tab="v"), app("b", tab="apagada"), app("c")]})
    assert data["launcher_tabs"] == [GAMES, VIDEOS]
    assert [each["tab"] for each in data["applications"]] == ["v", "", ""]


def test_ocultas_saem_da_fileira_e_so_ficam_gravadas_as_que_existem():
    shown = lambda *hidden: [each.id for each in categories.categories_of(schema.normalize(            # noqa: E731
        {"config_version": 15, "launcher_tabs": [LAUNCHERS, GAMES, VIDEOS], "hidden_categories": list(hidden)}))]
    assert shown() == ["*", "launchers", "g", "v"]
    assert shown("*", "g") == ["launchers", "v"]
    assert shown("*", "launchers", "g", "v") == ["*"], "o menu rápido não fica vazio"
    data = schema.normalize({"config_version": 15, "launcher_tabs": [GAMES], "hidden_categories": ["g", "apagada", "*", 3]})
    assert data["hidden_categories"] == ["*", "g"] and schema.normalize(data) == data
    assert schema.normalize({"hidden_categories": "x"})["hidden_categories"] == []
    assert [each.id for each in categories.categories_of({"hidden_categories": ["*"]})] == ["*"], "sem nenhuma criada"


def test_todos_tem_todos_e_cada_uma_so_os_seus():
    row = categories.categories_of({"launcher_tabs": [LAUNCHERS, GAMES, VIDEOS]})
    assert [(each.id, each.icon) for each in row] == [
        ("*", "view-app-grid-symbolic"), ("launchers", "input-gaming-symbolic"), ("g", "alarm-symbolic"), ("v", "")]
    apps = [app("a", tab="v"), app("b"), app("c", tab="g"), app("d", tab="v")]
    assert [categories.app_indices(apps, each.id) for each in row] == [(0, 1, 2, 3), (1,), (2,), (0, 3)]


def test_formato_14_ganha_launchers_como_categoria_comum_uma_vez_so():
    old = {"config_version": 14, "launcher_tabs": [GAMES], "hidden_categories": ["", "g"], "applications": [app("a"), app("b", tab="g")]}
    data = schema.normalize(old)
    assert data["launcher_tabs"] == [LAUNCHERS, GAMES] and data["hidden_categories"] == ["launchers", "g"]
    assert [each["tab"] for each in data["applications"]] == ["", "g"]
    assert schema.normalize(data) == data
    deleted = schema.normalize({**data, "launcher_tabs": [GAMES]})
    assert deleted["launcher_tabs"] == [GAMES] and deleted["hidden_categories"] == ["g"], "apagada, não volta"
    assert schema.LAUNCHERS_CATEGORY == LAUNCHERS, "a normalização não mexe no modelo"


def test_sem_launchers_o_aplicativo_sem_categoria_so_aparece_em_todos():
    row = categories.categories_of({"launcher_tabs": [GAMES]})
    assert [categories.app_indices([app("a"), app("b", tab="g")], each.id) for each in row] == [(0, 1), (1,)]


def test_todos_oculta_volta_se_sem_ela_um_aplicativo_nao_teria_categoria():
    def row(*tabs):
        config = {"config_version": 15, "launcher_tabs": list(tabs), "hidden_categories": ["*"], "applications": [app("a"), app("b", tab="g")]}
        return [each.id for each in categories.categories_of(schema.normalize(config))]
    assert row(LAUNCHERS, GAMES) == ["launchers", "g"]
    assert row(GAMES) == ["*", "g"], "sem Launchers, 'a' não estaria em lugar nenhum"
