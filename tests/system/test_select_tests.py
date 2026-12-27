"""Beta.11: o seletor dos perfis `affected` e `task` (`tools/select_tests.py`) não deixa teste de fora.

Proposta de reformulação dos testes, §5.3. A suíte completa do fechamento de cada beta continua sendo a conferência.
"""
import ast
import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import select_tests as st  # noqa: E402

spec = importlib.util.spec_from_file_location("run_tests_for_selector", ROOT / "tools/run-tests.py")
run_tests = importlib.util.module_from_spec(spec)
spec.loader.exec_module(run_tests)

T = ROOT / "tests"


@pytest.fixture(scope="module")
def index():
    return st.Index()


def names(paths):
    return {path.name for path in paths}


def every_test():
    return set(st.test_files())


# --- toda peça tem área -------------------------------------------------------------------------------
def test_todo_arquivo_de_src_tem_uma_area():
    files = [str(p.relative_to(ROOT)) for p in (ROOT / "src").rglob("*")
             if p.is_file() and "__pycache__" not in p.parts]
    assert files
    assert [f for f in files if st.src_areas(f) is None] == []
    assert all(set(st.src_areas(f)) <= set(st.GUI_AREAS) for f in files)


def test_todo_teste_de_tela_esta_numa_area():
    gui = [p for p in st.test_files() if st.is_gui(p)]
    assert gui and all(st.gui_area(p) in (*st.GUI_AREAS, "hardware") for p in gui)
    assert {st.gui_area(p) for p in gui} == {*st.GUI_AREAS, "hardware"}     # nenhuma área vazia


def test_modulo_que_um_teste_de_tela_importa_inclui_a_area_dele(index):
    """Se um teste da área X importa o módulo M, mudar M precisa rodar a área X."""
    wrong = []
    for path in st.test_files():
        if not st.is_gui(path) or st.gui_area(path) == "hardware":
            continue
        for module in st.imported_modules(path.read_text(encoding="utf-8")):
            if module in index.modules:
                file = str(index.modules[module].relative_to(ROOT))
                if st.gui_area(path) not in st.src_areas(file):
                    wrong.append((path.name, file))
    assert wrong == []


# --- seleção ------------------------------------------------------------------------------------------
def test_modulo_puro_seleciona_os_testes_dele(index):
    chosen = st.select(["src/input/spatial.py"], "affected", index)
    assert not chosen.full
    assert {"test_spatial_navigation.py", "test_dependency_rules.py", "test_undefined_names.py"} <= names(chosen.no_gui)
    assert "test_deb_build.py" not in names(chosen.no_gui)          # nada a ver com o pacote
    assert "test_config_store.py" not in names(chosen.no_gui)       # nem com a configuração


def test_modulo_compartilhado_seleciona_quem_o_usa_mesmo_por_outro_modulo(index):
    chosen = st.select(["src/config/schema.py"], "affected", index)
    assert {"test_config_store.py", "test_monitor_config_store.py",
            "test_pad_combo_monitor.py"} <= names(chosen.no_gui)
    # launcher.rules importa config.schema: quem só importa launcher.rules também entra
    assert "config.schema" in st.closure({"launcher.rules"}, index.graph)
    assert "test_launch_command.py" in names(chosen.no_gui)
    # input.spatial não chega a config.schema
    assert "config.schema" not in index.reach[T / "unit/test_spatial_navigation.py"]
    assert "test_spatial_navigation.py" not in names(chosen.no_gui)
    # peça das duas telas: no affected, de tela só quem a importa direto; no task, todas as áreas
    assert chosen.areas == set()
    assert chosen.gui and all("config.schema" in index.direct[p] for p in chosen.gui)
    task = st.select(["src/config/schema.py"], "task", index)
    assert task.areas == set(st.GUI_AREAS)
    assert task.gui == {p for p in every_test() if st.is_gui(p) and st.gui_area(p) != "hardware"}


def test_import_relativo_liga_o_modulo_a_quem_o_importa(index):
    """Beta.13: `from ..common.dialogs import ...` (em ui/components/dialog.py) era ignorado; mudar
    ui/common/dialogs.py deixava de fora quem só chega a ele pelo componente."""
    assert st.imported_modules("from ..gtk import Gtk\nfrom . import base\n", "ui.components.button") >= {
        "ui.gtk", "ui.gtk.Gtk", "ui.components", "ui.components.base"}
    assert "config.schema" in st.imported_modules("from . import schema\n", "config", is_package=True)
    assert st.imported_modules("from ..gtk import Gtk\n") == set()     # sem o nome de quem importa, nada a resolver
    assert "ui.common.dialogs" in index.graph["ui.components.dialog"]
    chosen = st.select(["src/ui/common/dialogs.py"], "affected", index)
    assert "test_characterization_cli.py" in names(chosen.no_gui)       # chega por ui.config -> ui.components


def test_peca_compartilhada_no_affected_roda_so_o_teste_de_tela_que_a_importa(index):
    chosen = st.select(["src/input/spatial.py"], "affected", index)
    assert names(chosen.gui) == {"test_focus_navigator_gui.py"}
    assert any("perfil task" in reason for reason in chosen.reasons)


def test_tela_do_launcher_roda_a_area_dele_e_a_comum_sem_as_outras(index):
    chosen = st.select(["src/ui/launcher/picker.py"], "affected", index)
    assert chosen.areas == {"launcher", "common"}
    assert {st.gui_area(p) for p in chosen.gui} == {"launcher", "common"}
    assert "test_launcher_focus.py" in names(chosen.gui)
    assert "test_remap_dialog.py" not in names(chosen.gui)



def test_perfil_task_roda_todos_os_sem_tela(index):
    chosen = st.select(["src/ui/launcher/picker.py"], "task", index)
    assert chosen.no_gui == {p for p in every_test() if not st.is_gui(p)}
    assert {st.gui_area(p) for p in chosen.gui} == {"launcher", "common"}


@pytest.mark.parametrize("changed", [
    "tests/conftest.py", "tests/support/gui_support.py", "tools/run-tests.py", "tools/select_tests.py",
    "pytest.ini", "src/novo.py", "src/ui_nova/tela.py", "tests/novo_auxiliar.py",
    "Make" + "file_que_nenhum_teste_cita",           # montado, para este arquivo não citá-lo
])
def test_sem_regra_ou_infraestrutura_amplia_para_a_suite_completa(index, changed):
    chosen = st.select([changed], "affected", index)
    assert chosen.full, chosen.reasons


def test_so_documentacao_nao_roda_nada(index):
    chosen = st.select(["docs/versoes/1.0.0-beta.11.md", "docs/planos/x.md"], "affected", index)
    assert not chosen.full and not chosen.no_gui and not chosen.gui


def test_documento_em_uso_roda_o_teste_dos_links(index):
    chosen = st.select(["docs/user/reference.md", "docs/features/x.md", "docs/working/workflow.md"], "affected", index)
    assert not chosen.full and names(chosen.no_gui) == {"test_docs_links.py"} and not chosen.gui
    chosen = st.select(["CHANGELOG.md"], "affected", index)
    assert not chosen.full and "test_docs_links.py" in names(chosen.no_gui)


def test_documento_dos_problemas_roda_tambem_a_conferencia_das_contas(index):
    guard = {"test_problem_guard.py"} if (Path(st.__file__).parents[1] / "docs/problems").is_dir() else set()
    for path in ("docs/problems/x.md", "docs/todo/x.md", "docs/architecture/overview.md"):
        assert names(st.select([path], "affected", index).no_gui) == {"test_docs_links.py"} | guard


def test_texto_citado_por_teste_roda_esse_teste(index):
    chosen = st.select(["CHANGELOG.md"], "affected", index)
    assert not chosen.full and "test_version.py" in names(chosen.no_gui)
    chosen = st.select(["install.sh"], "affected", index)
    assert "test_packaging_patterns.py" in names(chosen.no_gui)


def test_teste_mudado_roda_ele_e_quem_o_importa(index):
    chosen = st.select(["tests/integration/test_keyboard_combo_monitor.py"], "affected", index)
    assert names(chosen.no_gui) == {"test_keyboard_combo_monitor.py", "test_two_key_shortcut_monitor.py",
                                    "test_app_shortcuts.py"}
    chosen = st.select(["tests/gui/common/test_shortcut_toggle_gui.py"], "affected", index)
    assert names(chosen.gui) == {"test_shortcut_toggle_gui.py", "test_app_shortcut_launcher_gui.py"}


def test_apagado_ou_renomeado_nao_quebra_e_ainda_seleciona(index):
    chosen = st.select(["tests/unit/test_que_saiu.py", "tests/unit/test_spatial_navigation.py"], "affected", index)
    assert not chosen.full and names(chosen.no_gui) == {"test_spatial_navigation.py"}
    assert any("apagado" in reason for reason in chosen.reasons)
    # módulo apagado: quem ainda o importa é selecionado (e vai falhar, como deve)
    fake = st.Index.__new__(st.Index)
    fake.modules, fake.graph = index.modules, dict(index.graph)
    fake.texts, fake.local_imports, fake.direct = index.texts, index.local_imports, index.direct
    fake.reach = dict(index.reach)
    victim = T / "unit/test_spatial_navigation.py"
    fake.reach[victim] = index.reach[victim] | {"input.antigo"}
    chosen = st.select(["src/input/antigo.py"], "affected", fake)
    assert victim in chosen.no_gui


def test_git_conta_os_dois_nomes_do_renomeado_e_o_apagado(tmp_path):
    def git(*args):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=tmp_path, check=True,
                       capture_output=True)
    git("init", "-q")
    for name in ("a.py", "b.py", "c.py"):
        (tmp_path / name).write_text(name)
    git("add", ".")
    git("commit", "-qm", "base")
    git("mv", "a.py", "novo.py")
    (tmp_path / "b.py").unlink()
    (tmp_path / "c.py").write_text("mudou")
    (tmp_path / "d.py").write_text("novo")
    assert st.changed_files(tmp_path) == ["a.py", "b.py", "c.py", "d.py", "novo.py"]
    git("add", ".")
    git("commit", "-qm", "segundo")
    assert st.changed_files(tmp_path) == []
    assert st.changed_files(tmp_path, since="HEAD~1") == ["a.py", "b.py", "c.py", "d.py", "novo.py"]


# --- o executor com a seleção ---------------------------------------------------------------------------
def test_selecao_vira_processos_sem_repetir_nem_perder_arquivo(index):
    chosen = st.select(["src/ui/launcher/picker.py"], "task", index)
    no_gui = [name for part in run_tests.no_gui_parts(chosen.no_gui) for name in part]
    gui = run_tests.all_gui_targets(chosen.gui)
    assert len(no_gui) == len(set(no_gui)) and len(gui) == len(set(gui))
    assert sorted(no_gui) == sorted(str(p.relative_to(ROOT)) for p in chosen.no_gui)
    assert {target.split("::")[0] for target in gui} == {str(p.relative_to(ROOT)) for p in chosen.gui}


def test_arquivo_selecionado_entra_inteiro_com_classes_e_parametros(index):
    """A seleção é por arquivo: o pytest coleta tudo o que há nele (classes, herdados, parametrizados)."""
    path = T / "unit/test_device_identity.py"        # parametrizado, com classes
    chosen = st.select([str(path.relative_to(ROOT))], "affected", index)
    assert path in chosen.no_gui
    tree = ast.parse(path.read_text(encoding="utf-8"))
    assert any(isinstance(node, ast.ClassDef) for node in tree.body)
    assert "parametrize" in path.read_text(encoding="utf-8")


def test_relatorio_diz_o_que_ficou_fora_da_selecao(index):
    chosen = st.select(["src/ui/launcher/picker.py"], "affected", index)

    class Args:
        no_gui = gui_only = False
        gui_part = None
        extra = []
    report = run_tests.report_not_run(Args, run_tests.Counter(), [], False, chosen)
    assert report.startswith("Execução parcial.")
    assert "perfil affected:" in report and "fora da seleção" in report
    assert "config" in report and "remap" in report                  # áreas que não rodaram
    assert "a suíte completa continua pendente" in report


def test_dry_run_mostra_a_selecao_sem_rodar():
    proc = subprocess.run([sys.executable, str(ROOT / "tools/run-tests.py"), "--affected", "--changed",
                           "src/input/spatial.py", "--dry-run"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc.stderr
    assert "Perfil: affected" in proc.stdout and "tests/unit/test_spatial_navigation.py" in proc.stdout
    proc = subprocess.run([sys.executable, str(ROOT / "tools/run-tests.py"), "--affected", "--changed",
                           "docs/x.md"], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0 and "Nenhum teste a rodar" in proc.stdout
