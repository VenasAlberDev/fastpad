"""1.0.0-beta.3: `config/schema.py` e `config/store.py`, a camada única de configuração.

Os casos de arquivo corrompido e de gravação concorrente rodam aqui contra o store, com
processos de verdade. Os dois programas usam o mesmo `STORE` (o test_characterization_config.py, que os
comparava, saiu na beta.13).
"""
from __future__ import annotations

import copy
import json
import multiprocessing
import os
import stat
import sys
import threading
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from input import mouse  # noqa: E402
from config import schema, store as store_module  # noqa: E402
from config.store import ConfigStore  # noqa: E402
from input.keyboard import global_hotkey_codes  # noqa: E402

REAL_0132 = ROOT / "tests" / "data" / "config_0132_anon.json"
CORRUPT = '{"config_version": 12, "applications": [{"name": "A", "comm'
APP = {"name": "A", "command": "/bin/true", "arguments": ""}


@pytest.fixture
def path(tmp_path) -> Path:
    return tmp_path / "fastpad" / "config.json"


def write(path: Path, content) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = (content if isinstance(content, str) else json.dumps(content)).encode("utf-8")
    path.write_bytes(payload)
    return payload


# --- schema ----------------------------------------------------------------------------------------
def test_configuracao_real_da_0132_so_perde_os_campos_obsoletos():
    """Aplicativos, mapeamentos, atalhos, controles e opções chegam iguais ao formato atual."""
    raw = json.loads(REAL_0132.read_text(encoding="utf-8"))
    assert raw["config_version"] == 11
    data = schema.normalize(raw)
    expected = {key: value for key, value in raw.items() if key != "launcher_hotkey_codes"}
    expected["config_version"] = schema.CONFIG_VERSION
    expected["language"] = "system"
    expected.update({"mouse_pad_combo": [], "mouse_pointer_speed": 100, "mouse_scroll_speed": 100, "mouse_profiles": {},
                     "mouse_actions": mouse.actions_to_json(mouse.DEFAULT_ACTIONS),
                         "mouse_rules": mouse.rules_to_json(mouse.DEFAULT_RULES),
                     "display_rules": []})
    expected.update({"sounds_enabled": True, "sounds_volume": 85, "lock_screen": False, "login_background": ""})
    expected["applications"] = [
        {**{key: value for key, value in app.items() if key != "autostart_device"},
         "shortcut_keys": [], "shortcut_buttons": [], "tab": ""} for app in raw["applications"]]
    expected["launcher_tabs"] = expected["hidden_categories"] = []
    assert data == expected
    assert global_hotkey_codes(data) == {148, 425}
    assert schema.normalize(data) == data


def test_padroes_sao_completos_e_estaveis():
    data = schema.defaults()
    assert schema.normalize(data) == data
    assert set(schema.normalize(json.loads(REAL_0132.read_text(encoding="utf-8")))) == set(data)
    assert (data["applications"], data["default_application"]) == ([], "")
    assert global_hotkey_codes(data) == {148, 425}
    assert data["debug_logging"] is False
    data["applications"].append(APP)
    data["button_mapping"]["confirm"] = 1
    assert schema.defaults()["applications"] == [], "padrões compartilhados entre chamadas"
    assert schema.defaults()["button_mapping"]["confirm"] == 304


EXAMPLE = ROOT / "dev" / "local-defaults.example.json"


def test_padroes_locais_so_valem_sem_config_json(path, monkeypatch):
    monkeypatch.setenv("FASTPAD_LOCAL_DEFAULTS", str(EXAMPLE))
    data = ConfigStore(path).load()
    assert [app["name"] for app in data["applications"]] == ["Heroic", "Steam (Big Picture)"]
    assert data["default_application"] == "Heroic"
    assert global_hotkey_codes(data) == {148, 425}
    assert data["debug_logging"] is True
    write(path, {"config_version": 12, "applications": []})
    assert ConfigStore(path).load() == schema.defaults()


@pytest.mark.parametrize("content", [None, "{ quebrado", "[]", '{"applications": 3, "launcher_hotkey_code": "x"}'])
def test_padroes_locais_ausentes_ou_invalidos_dao_os_genericos(path, tmp_path, monkeypatch, content):
    local = tmp_path / "local.json"
    if content is not None:
        local.write_text(content, encoding="utf-8")
    monkeypatch.setenv("FASTPAD_LOCAL_DEFAULTS", str(local))
    assert ConfigStore(path).load() == schema.defaults()


def test_padroes_locais_so_na_arvore_de_codigo_fonte(tmp_path, monkeypatch):
    import paths
    assert paths.local_defaults_file() is None, "os testes não podem usar os padrões de quem desenvolve"
    monkeypatch.delenv("FASTPAD_LOCAL_DEFAULTS")
    assert paths.local_defaults_file() == ROOT / "dev" / "local-defaults.json"
    monkeypatch.setattr(paths, "APP_ROOT", tmp_path / "usr/lib/fastpad")       # instalado
    assert paths.local_defaults_file() is None


def test_padroes_locais_de_quem_desenvolve_ficam_fora_do_git():
    import subprocess
    if not (ROOT / ".git").exists():
        pytest.skip("fora de um checkout git")
    assert subprocess.run(["git", "-C", str(ROOT), "check-ignore", "-q", "dev/local-defaults.json"]).returncode == 0
    tracked = subprocess.run(["git", "-C", str(ROOT), "ls-files", "dev"], capture_output=True, text=True).stdout
    assert "dev/local-defaults.json" not in tracked.split()


def test_item_de_applications_que_nao_e_objeto_e_ignorado():
    """Code review da beta.1: `app.get` num texto derrubava os dois programas."""
    for version in (0, 3, 10, 11, 12, 13):
        data = schema.normalize({"config_version": version, "applications": ["steam", None, 3, [], APP]})
        assert data["applications"][0]["name"] == "A", version
        assert all(isinstance(app, dict) for app in data["applications"])
    assert schema.normalize({"applications": ["steam"]})["applications"] == []


@pytest.mark.parametrize("key", sorted(schema.defaults()))
@pytest.mark.parametrize("bad", [None, "texto", -1, 1e999, [], {}, [None], {"x": None}], ids=repr)
def test_valor_estragado_em_qualquer_chave_nao_derruba_e_o_resultado_e_valido(key, bad):
    raw = dict(schema.defaults(), **{key: bad})
    before = copy.deepcopy(raw)
    data = schema.normalize(raw)
    assert raw == before, "normalize alterou a entrada"
    assert {k: type(v) for k, v in data.items()} == {k: type(v) for k, v in schema.defaults().items()}
    assert schema.normalize(data) == data


def test_chave_desconhecida_e_preservada():
    assert schema.normalize({"applications": [APP], "futura": {"x": 1}})["futura"] == {"x": 1}


def test_campo_desconhecido_de_um_aplicativo_sobrevive_a_gravacao(path):
    """A categoria (`tab`) sumia ao gravar qualquer opção numa versão que ainda não a conhecia."""
    write(path, {"applications": [{**APP, "futuro": {"x": [1]}, "autostart_device": "serial:VELHO"}]})
    ConfigStore(path).update(lambda data: data.update(confirm_before_launch=False))
    app = json.loads(path.read_text(encoding="utf-8"))["applications"][0]
    assert app["futuro"] == {"x": [1]}
    assert "autostart_device" not in app, "o campo antigo, já convertido, não volta"


def test_sons_ausentes_ganham_o_padrao_e_os_invalidos_sao_corrigidos():
    old = schema.normalize({"config_version": 14, "applications": [APP]})
    assert (old["sounds_enabled"], old["sounds_volume"]) == (True, 85)
    data = schema.normalize({"sounds_enabled": False, "sounds_volume": 900})
    assert (data["sounds_enabled"], data["sounds_volume"]) == (False, 100)


def test_modo_mouse_mapa_vazio_fica_vazio_e_valor_invalido_volta_ao_padrao():
    data = schema.normalize({"applications": [APP], "mouse_actions": {}, "mouse_pointer_speed": "x",
                             "mouse_scroll_speed": 9999, "mouse_pad_combo": [310, 311], "mouse_profiles": {
                                 "pad": {"304": {"kind": "command", "value": " ~/a.sh "}, "305": {"kind": "system", "value": "?"},
                                         "316": {"kind": "button", "value": 1}}, "": {}, "ruim": 3}})
    assert data["mouse_actions"] == {}, "o usuário limpou todos os botões"
    assert (data["mouse_pointer_speed"], data["mouse_scroll_speed"]) == (100, mouse.MAX_SPEED)
    assert data["mouse_pad_combo"] == [], "sem o HOME, a combinação dispararia as funções dos botões"
    assert data["mouse_profiles"] == {"pad": {"304": {"kind": "command", "value": "~/a.sh"},
                                              "316": {"kind": "button", "value": 1}}}, "o HOME pode ter função desde o formato 16"
    assert schema.normalize(data) == data


def test_formato_mais_novo_nao_e_rebaixado():
    assert schema.normalize({"config_version": 99, "applications": [APP]})["config_version"] == 99


def test_formato_13_ganha_o_idioma_do_sistema_e_nao_perde_nada():
    """Beta.15: o formato 14 só acrescenta `language`; quem vem do 13 continua com o idioma do sistema."""
    old = {**schema.normalize({"applications": [APP], "debug_logging": True, "launcher_hotkey_code": 0}),
           "config_version": 13}
    old.pop("language")
    data = schema.normalize(old)
    assert data == {**old, "config_version": schema.CONFIG_VERSION, "language": "system"}
    assert schema.CONFIG_VERSION == 17


@pytest.mark.parametrize("value, expected", [
    ("system", "system"), ("pt_BR", "pt_BR"), ("en", "en"),
    ("fr", "system"), ("pt", "system"), ("", "system"), (None, "system"), (3, "system"), (["en"], "system"),
])
def test_idioma_invalido_vale_o_do_sistema(value, expected):
    assert schema.normalize({"config_version": 14, "applications": [APP], "language": value})["language"] == expected


def test_idioma_gravado_volta_igual(path):
    ConfigStore(path).update(lambda data: data.update(language="en"))
    assert json.loads(path.read_text(encoding="utf-8"))["language"] == "en"
    assert ConfigStore(path).load()["language"] == "en"


def test_chave_ausente_num_arquivo_antigo_mantem_o_que_valia():
    """Até a beta.2, sem essas chaves valiam a tecla 148 e o log ligado; atualizar não pode mudar isso."""
    for version in (None, 10, 11):
        data = schema.normalize({"config_version": version, "applications": [APP]})
        assert (data["launcher_hotkey_code"], data["debug_logging"]) == (148, True)
    kept = schema.normalize({"config_version": 11, "applications": [APP], "launcher_hotkey_code": 0,
                             "debug_logging": False})
    assert (kept["launcher_hotkey_code"], kept["debug_logging"]) == (0, False)
    new = schema.normalize({"config_version": 12, "applications": [APP]})
    assert (new["launcher_hotkey_code"], new["debug_logging"]) == (148, False)
    off = schema.normalize({"config_version": 12, "applications": [APP], "launcher_hotkey_code": 0})
    assert off["launcher_hotkey_code"] == 0, "quem escolheu ficar sem tecla continua sem"


def test_formato_antigo_e_lido_como_esta_sem_migracoes():
    """Decisão da 1.0: nada é adivinhado sobre formatos anteriores; o que há em comum é mantido."""
    mapping = dict(schema.DEFAULT_BUTTON_MAPPING, close=308, edit=307)
    heroic = {"name": "Heroic", "command": "/usr/bin/heroic", "arguments": "--fullscreen"}
    for version in (None, 0, 3, 8, 10, 11, "x"):
        data = schema.normalize({"config_version": version, "applications": [heroic], "debug_logging": False,
                                 "button_mapping": mapping, "button_mappings": {"serial:x": mapping}})
        assert data["button_mapping"] == data["button_mappings"]["serial:x"] == mapping
        assert [(app["name"], app["arguments"]) for app in data["applications"]] == [("Heroic", "--fullscreen")]
        assert data["debug_logging"] is False
        assert data["config_version"] == schema.CONFIG_VERSION



def test_campos_de_aplicativo_e_de_controle_de_formatos_antigos_continuam(path):
    """Vindo de test_runtime_features.py (formatos 4 e 7): ícone, abrir ao conectar e sem confirmação do
    aplicativo e o mapa do controle continuam; o que o arquivo não tinha ganha o padrão."""
    app = {"name": "Heroic", "command": "heroic", "arguments": "", "icon": "/tmp/heroic.png",
           "autostart_on_connect": True, "disable_confirmation": True}
    write(path, {"config_version": 4, "applications": [app], "default_application": "Heroic",
                 "button_mapping": {"confirm": 311, "back": 310}})
    data = ConfigStore(path).load()
    assert data["config_version"] == schema.CONFIG_VERSION
    kept = data["applications"][0]
    assert (kept["name"], kept["icon"], kept["autostart_on_connect"], kept["disable_confirmation"]) == (
        "Heroic", "/tmp/heroic.png", True, True)
    assert (data["button_mapping"]["confirm"], data["button_mapping"]["back"]) == (311, 310)
    assert data["button_mappings"] == {}
    assert data["autolaunch_devices"] == []

# --- leitura ---------------------------------------------------------------------------------------
def test_ler_nunca_grava(path):
    config = ConfigStore(path)
    assert config.load() == schema.defaults()
    assert not path.parent.exists()
    for content in (CORRUPT, {"config_version": 3, "applications": [APP]}, "[]"):
        payload = write(path, content)
        data = config.load()
        if content in (CORRUPT, "[]"):
            assert data == schema.defaults()      # ilegível: os padrões, sem tocar no arquivo
        assert path.read_bytes() == payload
        assert [p.name for p in path.parent.iterdir()] == ["config.json"]


def test_cache_so_rele_quando_o_arquivo_muda(path, monkeypatch):
    write(path, {"config_version": 12, "applications": [APP]})
    reads = []
    real_read = store_module._read
    monkeypatch.setattr(store_module, "_read", lambda p: reads.append(p) or real_read(p))
    config = ConfigStore(path)
    first = config.load()
    first["applications"].clear()       # a cópia é do chamador; o cache não muda
    for _ in range(5):
        assert config.load()["applications"][0]["name"] == "A"
    assert len(reads) == 1
    ConfigStore(path).update(lambda data: data.update(any_controller=False))    # "outro processo"
    reads.clear()
    assert config.load()["any_controller"] is False
    assert len(reads) == 1


def test_arquivo_ilegivel_usa_padroes_e_nunca_e_substituido(path, monkeypatch):
    payload = write(path, {"config_version": 12, "applications": [APP]})

    def denied(_path):
        raise PermissionError(13, "negado")
    monkeypatch.setattr(store_module, "_read", denied)
    config = ConfigStore(path)
    assert config.load() == schema.defaults()
    with pytest.raises(PermissionError):
        config.update(lambda data: data.update(any_controller=False))
    assert path.read_bytes() == payload


# --- gravação ----------------------------------------------------------------------------------------
def test_gravacao_cria_a_pasta_com_arquivo_privado_e_sem_sobras(path):
    data = ConfigStore(path).update(lambda data: data.update(confirm_before_launch=False))
    assert data["confirm_before_launch"] is False
    assert json.loads(path.read_text(encoding="utf-8")) == data
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    assert sorted(p.name for p in path.parent.iterdir()) == ["config.json", "config.lock"]


def test_sem_mudanca_o_arquivo_nao_e_regravado(path):
    write(path, schema.normalize(json.loads(REAL_0132.read_text(encoding="utf-8"))))
    before = path.stat()
    ConfigStore(path).update(lambda data: None)
    assert (path.stat().st_ino, path.stat().st_mtime_ns) == (before.st_ino, before.st_mtime_ns)


def test_c3_corrompido_ganha_copia_antes_de_ser_substituido(path):
    for content in (CORRUPT, "[]", '{"applications": 3}', ""):
        payload = write(path, content)
        ConfigStore(path).save(schema.defaults())
        assert path.with_name("config.json.corrupt").read_bytes() == payload
        assert json.loads(path.read_text(encoding="utf-8")) == schema.defaults()


def test_arquivo_de_antes_da_1_0_e_copiado_uma_vez(path):
    original = write(path, REAL_0132.read_text(encoding="utf-8"))
    backup = path.with_name("config.json.pre-1.0")
    config = ConfigStore(path)
    config.load()
    assert not backup.exists()
    config.update(lambda data: data.update(any_controller=False))
    assert backup.read_bytes() == original
    assert stat.S_IMODE(backup.stat().st_mode) == 0o600
    assert json.loads(path.read_text(encoding="utf-8"))["config_version"] == schema.CONFIG_VERSION
    config.update(lambda data: data.update(any_controller=True))
    write(path, {"config_version": 11, "applications": [APP]})      # volta para a versão antiga e atualiza de novo
    config.update(lambda data: None)
    assert backup.read_bytes() == original, "a cópia é a do primeiro arquivo e nunca é trocada"


def test_sem_copia_do_arquivo_antigo_nada_e_gravado(path, monkeypatch):
    payload = write(path, REAL_0132.read_text(encoding="utf-8"))

    def full(*_args):
        raise OSError(28, "disco cheio")
    monkeypatch.setattr(store_module, "_preserve_pre_1_0", full)
    with pytest.raises(OSError):
        ConfigStore(path).update(lambda data: data.update(any_controller=False))
    assert path.read_bytes() == payload


def test_instalacao_nova_nao_cria_copia(path):
    ConfigStore(path).update(lambda data: data.update(any_controller=False))
    ConfigStore(path).update(lambda data: data.update(any_controller=True))
    assert not path.with_name("config.json.pre-1.0").exists()


def test_se_a_copia_do_corrompido_falha_nada_e_gravado(path, monkeypatch):
    payload = write(path, CORRUPT)

    def full(*_args):
        raise OSError(28, "disco cheio")
    monkeypatch.setattr(store_module, "_preserve_corrupt", full)
    with pytest.raises(OSError):
        ConfigStore(path).save(schema.defaults())
    assert path.read_bytes() == payload


def test_falha_no_meio_da_gravacao_deixa_o_arquivo_anterior_e_solta_a_trava(path, monkeypatch):
    payload = write(path, {"config_version": 12, "applications": [APP]})
    config = ConfigStore(path)
    with monkeypatch.context() as patch:
        patch.setattr(store_module.os, "fsync", lambda _fd: (_ for _ in ()).throw(OSError(5, "E/S")))
        with pytest.raises(OSError):
            config.update(lambda data: data.update(any_controller=False))
    with pytest.raises(ZeroDivisionError):
        config.update(lambda data: 1 / 0)
    assert path.read_bytes() == payload
    assert sorted(p.name for p in path.parent.iterdir()) == ["config.json", "config.lock"]
    config.update(lambda data: data.update(any_controller=False))       # a trava ficou livre
    assert config.load()["any_controller"] is False


ROUNDS = 40
WORKERS = 4


def _increment(path: str, worker: int, start) -> None:
    config = ConfigStore(Path(path))
    start.wait(20)
    for _ in range(ROUNDS):
        config.update(lambda data: data.update({f"w{worker}": data.get(f"w{worker}", 0) + 1,
                                                "total": data.get("total", 0) + 1}))


def _read_while_writing(path: str, start, stop, bad) -> None:
    config = ConfigStore(Path(path))
    start.wait(20)
    last = 0
    while not stop.is_set():
        total = config.load().get("total", 0)
        if total < last:        # padrões (total 0) ou conteúdo antigo
            bad.value += 1
        last = max(last, total)


def test_c4_processos_simultaneos_nao_perdem_atualizacao_nem_leem_pela_metade(path):
    context = multiprocessing.get_context("spawn")
    start, stop, bad = context.Event(), context.Event(), context.Value("i", 0)
    ConfigStore(path).save(schema.defaults())
    writers = [context.Process(target=_increment, args=(str(path), n, start)) for n in range(WORKERS)]
    reader = context.Process(target=_read_while_writing, args=(str(path), start, stop, bad))
    for process in (*writers, reader):
        process.start()
    start.set()
    for process in writers:
        process.join(60)
    stop.set()
    reader.join(20)
    assert [process.exitcode for process in (*writers, reader)] == [0] * (WORKERS + 1)
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["total"] == WORKERS * ROUNDS
    assert [data[f"w{n}"] for n in range(WORKERS)] == [ROUNDS] * WORKERS
    assert bad.value == 0
    assert sorted(p.name for p in path.parent.iterdir()) == ["config.json", "config.lock"]


def test_c4_threads_do_mesmo_processo_tambem_nao_perdem_atualizacao(path):
    config = ConfigStore(path)
    errors = []

    def worker():
        try:
            for _ in range(ROUNDS):
                config.update(lambda data: data.update(total=data.get("total", 0) + 1))
                config.load()
        except BaseException as exc:    # noqa: BLE001 - qualquer falha conta
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(WORKERS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(60)
    assert errors == []
    assert config.load()["total"] == WORKERS * ROUNDS


def test_caminho_padrao_e_o_do_usuario(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    assert ConfigStore().path == tmp_path / ".config/fastpad/config.json"
    assert os.listdir(tmp_path) == []
