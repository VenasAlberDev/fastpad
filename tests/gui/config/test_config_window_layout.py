"""0.10.17: tabelas fixas, alinhamento e escala de espaçamento da janela de configurações."""
import unittest

import gui_support

HOME = gui_support.bootstrap()

from ui.common import dialogs  # noqa: E402
from ui.config import window as cg  # noqa: E402
from ui.config import devices_section  # noqa: E402
from gi.repository import Gtk  # noqa: E402

cg.find_gamepad = lambda path=None: None
devices_section.scan_connected_gamepads = lambda: [
    {"id": "serial:A", "name": "Pad A", "detail": "A"}, {"id": "serial:B", "name": "Pad B", "detail": "B"}]
BASE = {
    "config_version": 11, "any_controller": True, "confirm_before_launch": True,
    "debug_logging": False, "default_application": "App",
    "applications": [{"name": "App", "command": "/bin/true", "arguments": ""},
                     {"name": "Outro", "command": "/bin/true", "arguments": ""}],
    "autolaunch_devices": [], "button_mapping": {}, "button_mappings": {},
}
LONG = {**BASE, "applications": [
    {"name": "N" * 90, "command": "/usr/bin/" + "comando-muito-longo-" * 12, "arguments": "--argumento-longo " * 20},
    {"name": "Curto", "command": "x", "arguments": ""}]}


def box(widget, reference):
    x, y = widget.translate_coordinates(reference, 0, 0)
    return x, y, widget.get_allocated_width(), widget.get_allocated_height()


class Layout(unittest.TestCase):
    def open(self, config=BASE):
        gui_support.write_config(HOME, config)
        self.editor = cg.Editor()
        self.editor.win.resize(1100, 800)
        gui_support.pump(700)
        return self.editor

    def tearDown(self):
        self.editor.win.destroy()

    def sections(self):
        e = self.editor
        return [e.apps_section, e.categories_section, e.behavior_section, e.sounds_section, e.screens_section, e.device_section,
                e.displays_section, e.mouse_section, e.button_actions_section]

    # --- tabelas
    def test_tabelas_nao_sao_redimensionaveis_nem_reordenaveis(self):
        e = self.open()
        for view in (e.view, e.device_view):
            for column in view.get_columns():
                self.assertFalse(column.get_resizable(), column.get_title())
                self.assertFalse(column.get_reorderable(), column.get_title())
                self.assertFalse(column.get_clickable() and column.get_sort_column_id() >= 0)

    def test_tabelas_nunca_tem_rolagem_lateral_mesmo_com_conteudo_enorme(self):
        e = self.open(LONG)
        for view in (e.view, e.device_view):
            scroller = view.get_parent()
            self.assertEqual(scroller.get_policy()[0], Gtk.PolicyType.NEVER)
            hadj = scroller.get_hadjustment()
            self.assertLessEqual(hadj.get_upper(), hadj.get_page_size() + 1,
                                 f"rolagem lateral: conteúdo={hadj.get_upper()} visível={hadj.get_page_size()}")

    def test_conteudo_longo_nao_aumenta_a_largura_minima_da_janela(self):
        short = self.open().win.get_preferred_width().minimum_width
        self.editor.win.destroy()
        long_ = self.open(LONG).win.get_preferred_width().minimum_width
        self.assertEqual(short, long_)

    def test_largura_minima_da_janela_cabe_na_largura_padrao_de_abertura(self):
        # 0.10.18: o seletor "Opção Inicial" ficou largo (280 px) a pedido do usuário; a janela continua
        # abrindo (1040 px) sem precisar de mais que isso.
        self.assertLessEqual(self.open().win.get_preferred_width().minimum_width, 1040)

    def test_espacamento_entre_colunas_reduzido(self):
        e = self.open()
        for view in (e.view, e.device_view):
            for column in view.get_columns():
                for renderer in column.get_cells():
                    if isinstance(renderer, Gtk.CellRendererText):
                        self.assertLessEqual(renderer.get_property("xpad"), 6)

    def test_colunas_secundarias_mostram_o_conteudo_normal_sem_elipse(self):
        e = self.open()
        labels = {"Executável": "/usr/bin/heroic", "Identificador": "serial:5fc368d817e4", "Estado": "Desconectado"}
        for view in (e.view, e.device_view):
            for column in view.get_columns():
                sample = labels.get(column.get_title())
                if sample:
                    layout = view.create_pango_layout(sample)
                    width = layout.get_pixel_size()[0] + 2 * 6
                    self.assertGreaterEqual(column.get_width(), width, f"{column.get_title()} trunca o conteúdo comum")

    # --- alinhamento
    def test_todas_as_secoes_tem_as_mesmas_bordas_esquerda_e_direita(self):
        e = self.open()
        edges = {(box(s, e.win)[0], box(s, e.win)[0] + box(s, e.win)[2]) for s in self.sections()}
        self.assertEqual(len(edges), 1, f"bordas divergentes: {edges}")

    def test_ajuda_alinhada_a_borda_direita_da_tabela_e_titulo_a_esquerda(self):
        e = self.open()
        table = e.view.get_parent()
        tx, _ty, tw, _th = box(table, e.win)
        hx, _hy, hw, _hh = box(e.help_button, e.win)
        self.assertEqual(hx + hw, tx + tw, "Ajuda deve terminar na borda direita da tabela")
        title = e.apps_section.get_children()[0].get_children()[0]
        self.assertEqual(box(title, e.win)[0], tx, "título 'Aplicativos' alinhado à esquerda da tabela")

    def test_linha_de_botoes_alinha_com_a_tabela(self):
        e = self.open()
        tx, _y, tw, _h = box(e.view.get_parent(), e.win)
        self.assertEqual(box(e.action_buttons[0], e.win)[0], tx)
        cx, _cy, cw, _ch = box(e.default_combo, e.win)
        self.assertEqual(cx + cw, tx + tw, "'Opção Inicial' termina na borda direita da tabela")

    def test_remover_controle_alinhado_a_esquerda_da_tabela_de_controles(self):
        # 0.10.20: o botão Remapear saiu do cabeçalho; "Remover" (controles) segue o alinhamento da tabela.
        e = self.open()
        tx, _y, _tw, _h = box(e.device_view.get_parent(), e.win)
        bx, by, _bw, _bh = box(e.remove_device_button, e.win)
        self.assertEqual(bx, tx)
        self.assertGreater(by, box(e.device_view.get_parent(), e.win)[1] + box(e.device_view.get_parent(), e.win)[3] - 2)

    def test_conteudo_de_todas_as_secoes_comeca_no_mesmo_recuo(self):
        e = self.open()
        left = box(e.apps_section, e.win)[0]
        insets = set()
        for section in self.sections():
            first = section.get_children()[0]
            insets.add(box(first, e.win)[0] - box(section, e.win)[0])
        self.assertEqual(len(insets), 1, f"recuos diferentes: {insets}")

    # --- espaçamento
    def test_distancia_entre_secoes_e_a_mesma_e_maior_que_antes(self):
        e = self.open()
        gaps = []
        sections = self.sections()
        for upper, lower in zip(sections, sections[1:]):
            _x, y1, _w, h1 = box(upper, e.settings_content)
            _x, y2, _w, _h = box(lower, e.settings_content)
            gaps.append(y2 - (y1 + h1))
        self.assertEqual(set(gaps), {cg.UI_GAP_L}, gaps)
        self.assertGreaterEqual(cg.UI_GAP_L, 24)

    def test_padding_interno_das_secoes_e_igual(self):
        e = self.open()
        paddings = set()
        for section in self.sections():
            first = section.get_children()[0]
            paddings.add(box(first, e.win)[1] - box(section, e.win)[1])
        self.assertEqual(len(paddings), 1, f"padding superior diferente entre seções: {paddings}")

    def test_titulos_de_secao_usam_o_mesmo_estilo(self):
        e = self.open()
        sizes = set()
        for section in self.sections():
            title = section.get_children()[0]
            label = title if isinstance(title, Gtk.Label) else title.get_children()[0]
            self.assertTrue(label.get_style_context().has_class("settings-title"))
            sizes.add(label.get_style_context().get_property("font", Gtk.StateFlags.NORMAL).get_size())
        self.assertEqual(len(sizes), 1, f"tamanhos de título diferentes: {sizes}")

    def test_itens_dentro_da_secao_seguem_a_escala(self):
        e = self.open()
        children = e.apps_section.get_children()
        self.assertEqual(children[1:3], [e.view.scroller, e.view.hint], "a legenda logo abaixo da tabela")
        for above, below in zip(children, children[1:]):
            _x, ay, _w, ah = box(above, e.win)
            _x, by, _w, _bh = box(below, e.win)
            self.assertEqual(by - (ay + ah), dialogs.UI_GAP_M)

    def test_help_e_titulo_rolam_com_o_conteudo(self):
        e = self.open()
        self.assertTrue(e._widget_is_descendant(e.help_button, e.settings_scroll))
