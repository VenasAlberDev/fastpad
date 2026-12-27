"""Tela de login e bloqueio: cabe em cada resolução, tudo é alcançável pelo controle, e a senha só aparece se pedida."""
from __future__ import annotations

import time

import pytest

import gui_support

gui_support.bootstrap()

import paths  # noqa: E402
from input import password_keys as keys  # noqa: E402
from system.machine_status import Battery  # noqa: E402
from ui.common import theme  # noqa: E402
from ui.gtk import Gdk, GdkPixbuf, Gtk  # noqa: E402
from ui.login import button_hints  # noqa: E402
from ui.login.scale import Scale  # noqa: E402
from ui.login.keyboard_view import Face  # noqa: E402
from ui.login.screen import LoginScreen, Person  # noqa: E402

PEOPLE = (Person("Ana"), Person("Beto"), Person("Um nome comprido o bastante para não caber na tela"))
MOMENT = time.strptime("2026-12-25 20:40", "%Y-%m-%d %H:%M")


@pytest.fixture
def make():
    windows, providers = [], []
    Gtk.Settings.get_default().set_property("gtk-enable-animations", False)       # as transições têm testes próprios

    def build(width=1920, height=1080, **state):
        actions = []
        screen = LoginScreen(width, height, lambda *action: actions.append(action), clock=lambda: MOMENT)
        provider = screen.scale.provider()
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)
        providers.append(provider)
        window = Gtk.OffscreenWindow()
        window.add(screen)
        windows.append(window)
        screen.update(**{"people": PEOPLE, "person": 1, "session": "Cinnamon", "system": "Linux Mint", "network": True,
                         "battery": Battery(84), "family": "playstation", **state})
        window.show_all()
        settle()
        return screen, actions
    yield build
    for window in windows:
        window.destroy()
    for provider in providers:
        Gtk.StyleContext.remove_provider_for_screen(Gdk.Screen.get_default(), provider)


def settle():
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)


def shown_texts(widget):
    if not widget.get_mapped():
        return []
    if isinstance(widget, (Gtk.Label, Face)):
        return [widget.get_text()]
    children = widget.get_children() if isinstance(widget, Gtk.Container) else []
    return [text for child in children for text in shown_texts(child)]


def box(widget, screen):
    x, y = widget.translate_coordinates(screen, 0, 0)
    return x, y, x + widget.get_allocated_width(), y + widget.get_allocated_height()


@pytest.mark.parametrize("size", [(1920, 1080), (2560, 1440), (3840, 2160), (1366, 768), (1920, 1200), (3440, 1440)])
def test_cabe_na_tela_sem_uma_parte_sobre_a_outra(make, size):
    screen, _actions = make(*size, message="Senha incorreta. Tente de novo.", original=True)
    assert (screen.get_allocated_width(), screen.get_allocated_height()) == size
    parts = [box(part, screen) for part in (screen.system, screen.center, screen.session, screen.hints, screen.original, screen.power)]
    for left, top, right, bottom in parts:
        assert 0 <= left < right <= size[0] and 0 <= top < bottom <= size[1]
    for index, one in enumerate(parts):
        for other in parts[index + 1:]:
            assert one[2] <= other[0] or other[2] <= one[0] or one[3] <= other[1] or other[3] <= one[1], (one, other)


@pytest.mark.parametrize("size", [(1920, 1080), (1280, 800), (1024, 768)])
def test_sessao_de_nome_comprido_nao_entra_nas_legendas(make, size):
    screen, _actions = make(*size, session="Cinnamon on Wayland (Experimental)", revealed="abc", typed=3)
    session, hints, power = (box(part, screen) for part in (screen.session, screen.hints, screen.power))
    assert 0 <= session[0] and session[2] <= hints[0] and hints[2] <= power[0]


def test_mostrar_e_ocultar_a_senha_nao_mexe_nas_legendas(make):
    screen, _actions = make(typed=3)
    before, texts = [box(hint, screen) for hint in screen.hints.get_children()], shown_texts(screen.hints)
    screen.update(revealed="abc")
    settle()
    assert shown_texts(screen.hints) != texts
    assert [box(hint, screen) for hint in screen.hints.get_children()] == before


def test_o_controle_alcanca_tudo_a_partir_de_qualquer_lugar(make):
    screen, _actions = make(original=True)
    start, seen, waiting = screen.selected, set(), [screen.selected]
    while waiting:
        here = waiting.pop()
        if here in seen:
            continue
        seen.add(here)
        for direction in ("up", "down", "left", "right"):
            screen.selected = here
            if screen.move(direction):
                waiting.append(screen.selected)
    assert start in seen and seen == set(screen.items())


@pytest.mark.parametrize("there, back", (("up", "down"), ("down", "up")))
def test_subir_ou_descer_e_voltar_cai_na_mesma_tecla(make, there, back):
    """As teclas da terceira linha ficam no meio de duas da segunda: o vizinho calculado, na volta, seria outro."""
    screen, _actions = make(original=True)
    for start in list(screen.items()):
        screen.selected = start
        steps = 0
        while screen.move(there):
            steps += 1
        for _ in range(steps):
            assert screen.move(back)
        assert screen.selected == start


@pytest.mark.parametrize("size", [(1920, 1080), (2560, 1440), (3840, 2160), (1366, 768), (1280, 720)])
def test_cada_letra_desce_para_a_sua_e_sobe_de_volta_em_qualquer_tamanho(make, size):
    """D e S desciam as duas para o Z; e um arredondamento de 1 pixel mudava isso de uma tela para outra."""
    screen, _actions = make(*size)
    row = {key.text: (1, column) for column, key in enumerate(screen.keys.rows()[1])}
    for above, below in zip("sdfghjk", "zxcvbnm"):
        screen.selected = row[above]
        screen.move("down")
        assert screen.keyboard.key(*screen.selected).text == below
        screen.move("left"), screen.move("right")           # sem caminho de volta: vale o vizinho calculado
        screen.move("up")
        assert screen.selected == row[above]


def test_andar_de_lado_esquece_o_caminho(make):
    screen, _actions = make()
    screen.selected = (1, 8)                                # l
    screen.move("down")
    below = screen.selected
    screen.move("right"), screen.move("left")
    assert screen.selected == below == (2, 7)               # m
    screen.move("up")
    assert screen.selected == (1, 7), "sem caminho de volta, vale o vizinho calculado"


@pytest.mark.parametrize("size", [(1920, 1080), (3840, 2160), (1366, 768)])
def test_para_os_lados_o_teclado_da_a_volta_em_cada_linha(make, size):
    screen, _actions = make(*size, original=True)
    for row, caps in enumerate(screen.keyboard.caps):
        screen.selected = (row, 0)
        walked = []
        for _ in caps:
            screen.move("right")
            walked.append(screen.selected)
        assert walked == [(row, column) for column in range(1, len(caps))] + [(row, 0)]
        assert screen.move("left") and screen.selected == (row, len(caps) - 1)


def test_fora_do_teclado_os_lados_continuam_parando_na_ponta(make):
    screen, _actions = make()
    screen.selected = "power"
    assert not screen.move("right") and screen.selected == "power"


def test_selecionar_digita_a_tecla_marcada(make):
    screen, actions = make()
    screen.move("right")
    screen.select()
    assert actions == [("type", "w")]
    assert [key for key, item in screen.items().items() if item.get_style_context().has_class("selected")] == [(0, 1)]


def test_trocar_a_pagina_troca_o_que_as_teclas_mostram_e_digitam(make):
    screen, actions = make()
    screen.next_page()
    settle()
    assert "1" in shown_texts(screen.keyboard) and "q" not in shown_texts(screen.keyboard)
    screen.select()
    assert actions == [("type", "1")]


def test_a_senha_so_aparece_quando_pedida(make):
    screen, _actions = make(typed=5)
    settle()
    assert screen.typed.get_text() == "●●●●●"
    screen.update(revealed="segredo")
    assert screen.typed.get_text() == "segredo"
    screen.update(revealed=None)
    settle()
    assert "segredo" not in " ".join(shown_texts(screen))


@pytest.mark.parametrize("state", [{}, {"typed": 3}, {"typed": 3, "revealed": "abc"}], ids=["vazio", "escondida", "à mostra"])
def test_o_olho_esta_sempre_no_campo(make, state):
    screen, _actions = make(**state)
    assert screen.eye.get_mapped()


def test_a_foto_da_pessoa_aparece_no_lugar_do_desenho(make, tmp_path):
    photo = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, 300, 120)
    photo.fill(0xD01010FF)
    photo.savev(str(tmp_path / "foto.png"), "png", [], [])
    screen, _actions = make(people=(Person("Ana", str(tmp_path / "foto.png")),), person=0)
    left, top, right, bottom = box(screen.person_buttons[0], screen)
    shot = screen.get_toplevel().get_pixbuf()
    offset = (top + bottom) // 2 * shot.get_rowstride() + (left + right) // 2 * shot.get_n_channels()
    assert tuple(shot.get_pixels()[offset:offset + 3]) == (0xD0, 0x10, 0x10)


def test_senha_comprida_nao_alarga_o_campo(make):
    screen, _actions = make(typed=3)
    before = screen.password.get_allocated_width()
    screen.update(typed=200)
    settle()
    assert screen.password.get_allocated_width() == before


def test_sem_controle_o_teclado_e_a_legenda_somem_e_o_mouse_continua(make):
    screen, actions = make(family="")
    assert not screen.keyboard.get_mapped() and not screen.hints.get_mapped() and screen.password.get_mapped()
    screen.power.clicked()
    assert actions == [("power", None)]
    screen.update(family="xbox")
    settle()
    assert screen.keyboard.get_mapped() and screen.hints.get_mapped()


def test_o_controle_que_chega_depois_comeca_pelo_teclado(make):
    screen, actions = make(family="")
    screen.update(family="xbox")
    settle()
    screen.select()
    assert actions == [("type", "q")]


def test_a_lista_prende_a_selecao_e_a_devolve_ao_fechar(make):
    screen, actions = make()
    screen.selected = "power"
    screen.update(choices=("Suspender", "Desligar"), choices_title="Desligar")
    settle()
    assert set(screen.items()) == {("choice", 0), ("choice", 1)}
    assert screen.move("down") and not screen.move("down")
    screen.select()
    assert actions == [("choice", 1)]
    screen.update(choices=())
    assert screen.selected == "power" and not screen.panel.get_visible()


def test_o_erro_marca_o_campo_e_sai_depois(make):
    screen, _actions = make(failed=True, message="Senha incorreta")
    assert screen.password.get_style_context().has_class("error") and "Senha incorreta" in shown_texts(screen)
    screen.update(failed=False, message="")
    assert not screen.password.get_style_context().has_class("error")


def test_escolher_outra_pessoa(make):
    screen, actions = make()
    screen.person_buttons[2].clicked()
    assert actions == [("person", 2)]
    screen.selected = ("person", 2)
    screen.update(person=2)
    assert screen.selected == (0, 0)
    assert screen.name.get_text() == PEOPLE[2].name and set(screen.person_buttons) == {1, 2}


def test_foto_e_fundo_que_nao_abrem_nao_impedem_a_tela(make, tmp_path, monkeypatch):
    broken = tmp_path / "foto.png"
    broken.write_text("não é imagem")
    monkeypatch.setattr("ui.login.screen.BACKGROUND", "nao-existe.jpg")
    screen, _actions = make(people=(Person("Ana", str(broken)),), person=0)
    assert screen.background is False and "Ana" in shown_texts(screen)


@pytest.mark.parametrize("family", button_hints.FAMILIES)
def test_todo_botao_da_legenda_tem_desenho_e_texto(make, family):
    assert set(keys.BUTTONS.values()) == set(button_hints.hint_texts())
    for position in keys.BUTTONS:
        assert Scale(1920, 1080).picture(paths.icons_dir() / f"buttons/{family}/{position}.svg", 40) is not None


def test_folha_com_erro_cai_na_de_contingencia(monkeypatch):
    monkeypatch.setattr(theme, "sheet_text", lambda _sheet: ".login { color: ")
    assert ".password" in Scale(1920, 1080).provider().to_string()


def test_os_tamanhos_da_folha_acompanham_a_tela():
    assert Scale(3840, 2160).css("a { border: 2px solid; margin: 1.5px }") == "a { border: 4.00px solid; margin: 3.00px }"


def test_canto_sem_uso_some_e_o_controle_nao_o_alcanca(make):
    """No bloqueio não há desligar, e trocar de usuário depende do sistema."""
    screen, actions = make(family="", session="", power=False, people=PEOPLE[:1], person=0)
    assert not screen.session.get_mapped() and not screen.power.get_mapped()
    assert screen.items() == {} and not screen.move("down")
    screen.select()
    assert actions == []
    screen.update(session="Trocar usuário", family="xbox")
    settle()
    assert screen.session.get_mapped() and "session" in screen.items() and "power" not in screen.items()


def test_sem_controle_ja_nasce_no_meio_da_tela(make):
    screen, _actions = make(family="")
    parts = [box(part, screen) for part in (screen.people, screen.message)]
    assert abs((parts[0][1] + parts[-1][3]) / 2 - 540) <= 1


def moving(condition, seconds=3):
    end = time.monotonic() + seconds
    while not condition() and time.monotonic() < end:
        Gtk.main_iteration_do(False)
        time.sleep(0.002)
    return condition()


def test_o_teclado_chega_e_sai_aos_poucos_e_a_selecao_ja_vale(make):
    screen, actions = make(family="", typed=0)
    Gtk.Settings.get_default().set_property("gtk-enable-animations", True)
    alone = screen.center.get_margin_top()
    screen.update(family="xbox")
    screen.select()
    assert actions == [("type", "q")] and screen.mode.value < 1
    assert moving(lambda: 0 < screen.mode.value < 1)
    assert moving(lambda: screen.mode.value == 1)
    assert screen.center.get_margin_top() < alone and not screen.pictures.moving
    screen.update(family="")
    assert screen.keyboard.get_visible()
    assert moving(lambda: not screen.keyboard.get_visible()) and screen.center.get_margin_top() == alone


def test_trocar_de_ideia_no_meio_da_transicao_volta_dali(make):
    screen, _actions = make(family="")
    Gtk.Settings.get_default().set_property("gtk-enable-animations", True)
    screen.update(family="xbox")
    assert moving(lambda: screen.mode.value > 0.3)
    screen.update(family="")
    assert moving(lambda: screen.mode.value == 0) and not screen.keyboard.get_visible()


def test_bolinhas_animadas_acabam_no_numero_certo_e_param(make):
    screen, _actions = make(typed=2)
    Gtk.Settings.get_default().set_property("gtk-enable-animations", True)
    screen.update(typed=5)
    screen.update(typed=1)
    assert screen.typed.get_text() == "●" and screen.typed.ticking
    assert moving(lambda: not screen.typed.ticking) and not screen.typed.dying


def test_o_cursor_pisca_depois_para_aceso_e_some_ao_conferir(make, monkeypatch):
    monkeypatch.setattr("ui.login.typed_view.BLINK", 10)
    screen, _actions = make(typed=1)
    screen.update(typed=2)
    assert moving(lambda: not screen.typed.lit) and moving(lambda: screen.typed.blinker is None) and screen.typed.lit

    def green():
        """Pontos com a cor do cursor na área do texto."""
        settle()
        shot, (left, top, right, bottom) = screen.get_toplevel().get_pixbuf(), box(screen.typed, screen)
        pixels, row, step = shot.get_pixels(), shot.get_rowstride(), shot.get_n_channels()
        return sum(tuple(pixels[y * row + x * step:y * row + x * step + 3]) == (0x6F, 0xE0, 0x8A) for y in range(top, bottom)
                   for x in range(left, right))
    assert moving(lambda: green() > 50)
    screen.update(busy=True)
    assert moving(lambda: green() == 0)


@pytest.mark.parametrize("battery, low", [(Battery(15), True), (Battery(15, True), False), (Battery(90), False)])
def test_a_bateria_e_um_icone_com_a_porcentagem(make, battery, low):
    screen, _actions = make(battery=battery)
    icon = screen.status.get_children()[-1]
    assert icon.low == low and icon.get_accessible().get_name() == f"{battery.level}%"
    screen.update(battery=None)
    assert len(screen.status.get_children()) == 2


def test_no_caminho_a_pessoa_esta_entre_os_dois_lugares(make):
    """O que se vê, não onde o widget está: quem desenha durante a transição são as imagens das partes."""
    screen, _actions = make(family="", people=(Person("Ana"),), person=0)

    def ring():
        """Onde começa o contorno claro da foto, no meio da tela."""
        shot = screen.get_toplevel().get_pixbuf()
        pixels, row, step = shot.get_pixels(), shot.get_rowstride(), shot.get_n_channels()
        return next(y for y in range(60, 700) if min(pixels[y * row + 960 * step:y * row + 960 * step + 3]) > 200)
    alone, seen = ring(), []
    Gtk.Settings.get_default().set_property("gtk-enable-animations", True)
    screen.mode.seconds = 0.6
    screen.update(family="xbox")
    assert moving(lambda: screen.mode.value > 0 and (seen.append(ring()) or not screen.pictures.moving))
    settle()
    end = ring()
    assert end < alone and seen == sorted(seen, reverse=True)
    assert any(end + 10 < place < alone - 10 for place in seen)


def test_sem_mudanca_a_tela_nao_e_redesenhada(make):
    """O bloqueio atualiza a tela 10 vezes por segundo: redesenhá-la à toa travava a navegação."""
    screen, _actions = make(typed=0, busy=True)                 # conferindo, o cursor não pisca
    drawn = []
    screen.connect("draw", lambda *_draw: drawn.append(True) and False)
    for _time in range(5):
        screen.update(typed=0, message="", busy=True)
        screen.tick()
        settle()
    assert drawn == []


@pytest.mark.parametrize("act", [lambda screen: screen.press_key("shift"), lambda screen: screen.next_page(), lambda screen: screen.move("right"),
                                 lambda screen: screen.update(typed=screen.state.typed + 1)], ids=["shift", "pagina", "andar", "letra"])
def test_usar_o_teclado_nao_redesenha_o_resto_da_tela(make, act):
    """Em 4K, cada troca custava até 300 ms: remontar a tela inteira e refazer as sombras."""
    screen, _actions = make()
    drawn = []
    for name in ("system", "people", "session", "hints"):
        getattr(screen, name).connect("draw", lambda _part, _context, name=name: drawn.append(name) and False)
    screen.queue_draw()
    settle()
    assert set(drawn) == {"system", "people", "session", "hints"}, "redesenhar tudo é percebido"
    drawn.clear()
    act(screen)
    settle()
    assert not drawn


def test_a_senha_errada_balanca_o_campo_e_ele_volta_ao_lugar(make):
    screen, _actions = make(typed=3)
    Gtk.Settings.get_default().set_property("gtk-enable-animations", True)
    before = box(screen.password, screen)
    for _attempt in range(2):
        screen.update(typed=0, failed=True, message="Senha incorreta")
        assert screen.shake.running and screen.pictures.moving
        assert moving(lambda: not screen.pictures.moving) and box(screen.password, screen) == before
        screen.update(failed=False, message="")


def test_no_erro_nada_do_campo_fica_verde(make):
    screen, _actions = make(family="")
    screen.update(typed=2)
    screen.update(typed=0, failed=True, message="Senha incorreta")
    settle()
    shot, (left, top, right, bottom) = screen.get_toplevel().get_pixbuf(), box(screen.password, screen)
    pixels, row, step = shot.get_pixels(), shot.get_rowstride(), shot.get_n_channels()
    near = round(30 * screen.scale.factor)
    for y in range(top - near, bottom + near):
        for x in range(left - near, right + near, 2):
            red, green, blue = pixels[y * row + x * step:y * row + x * step + 3]
            assert green <= max(red, blue) + 12, (x - left, y - top, (red, green, blue))


def test_conferindo_a_senha_o_campo_mostra_que_trabalha_e_depois_para(make):
    screen, _actions = make(typed=2)
    Gtk.Settings.get_default().set_property("gtk-enable-animations", True)
    screen.update(typed=0, busy=True)

    def field():
        shot, (left, top, right, bottom) = screen.get_toplevel().get_pixbuf(), box(screen.typed, screen)
        return shot.new_subpixbuf(left, top, right - left, bottom - top).get_pixels()
    end = time.monotonic() + 0.5
    moving(lambda: time.monotonic() > end)
    first = field()
    assert moving(lambda: field() != first) and screen.typed.ticking
    screen.update(busy=False, failed=True, message="Senha incorreta")
    assert moving(lambda: not screen.typed.ticking)


def test_ao_mudar_de_estado_nao_sobra_brilho_da_cor_anterior(make):
    """Numa janela de verdade: na de fora da tela tudo é refeito a cada quadro. O que se vê tem de ser igual a refazer tudo."""
    screen, _actions = make(typed=2)
    offscreen = screen.get_toplevel()
    offscreen.remove(screen)
    window = Gtk.Window(type=Gtk.WindowType.POPUP)
    window.set_default_size(1920, 1080)
    window.add(screen)
    window.show_all()
    screen.typed.lit = True
    gui_support.wait_shown(window)

    def seen():
        for _time in range(12):
            settle()
            time.sleep(0.01)
        screen.typed._rest()                        # o cursor não pisca no meio da comparação
        screen.typed.lit = True
        return Gdk.pixbuf_get_from_window(Gdk.get_default_root_window(), 300, 100, 1320, 900).get_pixels()
    changes = [{"family": ""}, {"busy": True, "typed": 0}, {"busy": False, "failed": True}, {"failed": False, "typed": 1},
               {"family": "xbox"}, {"busy": True}, {"busy": False}]
    try:
        for change in [*changes, "down", "down", "down", "up", "right"]:
            screen.move(change) if isinstance(change, str) else screen.update(**change)
            partial = seen()
            window.queue_draw()
            whole = seen()                          # até 6 de 255: arredondamento da sombra; o brilho que sobrava passa de 40
            assert partial == whole or max(abs(a - b) for a, b in zip(partial, whole)) <= 6, change
    finally:
        window.remove(screen)
        offscreen.add(screen)
        window.destroy()


def png(width, height, color):
    picture = GdkPixbuf.Pixbuf.new(GdkPixbuf.Colorspace.RGB, False, 8, width, height)
    picture.fill(color)
    return picture.save_to_bufferv("png", [], [])[1]


def pixel(surface, x, y):
    found = Gdk.pixbuf_get_from_surface(surface, x, y, 1, 1)
    return tuple(found.get_pixels()[:3])


def test_o_nome_tem_contorno_escuro_sobre_um_fundo_claro(make):
    """O nome é quase branco: numa imagem clara, só o contorno o separa do fundo. Ele tem de ser fechado: saindo do fundo e
    passando só pelo que é claro, não se chega a nenhuma letra."""
    screen, _actions = make()
    screen.photo, screen.background, screen.wallpaper = png(64, 36, 0xFFFFFFFF), None, None
    screen.queue_draw()
    settle()
    left, top, right, bottom = box(screen.name, screen)
    picture = screen.get_toplevel().get_pixbuf()
    data, stride, step = picture.get_pixels(), picture.get_rowstride(), picture.get_n_channels()
    shade = {(x, y): tuple(data[y * stride + x * step + each] for each in range(3)) for x in range(left, right) for y in range(top, bottom)}
    letters = {place for place, value in shade.items() if value == (0xF2, 0xF5, 0xF8)}      # a cor do texto
    assert len(letters) > 200, "o nome não está onde se procura"
    outside, waiting = set(), [(left, top)]
    while waiting:
        x, y = place = waiting.pop()
        if place not in outside and shade.get(place, (0,))[0] > 128:
            outside.add(place)
            waiting += [(x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)]
    assert outside and not outside & letters


@pytest.mark.parametrize("size", [(400, 100), (100, 400), (3000, 2000)], ids=["larga", "alta", "maior que a tela"])
def test_fundo_escolhido_cobre_a_tela_inteira(size):
    screen = LoginScreen(1280, 720, lambda *_action: None, photo=png(*size, 0xC02040FF))
    screen.read_background()
    assert (screen.background.get_width(), screen.background.get_height()) == (1280, 720)
    assert {pixel(screen.background, x, y) for x in (0, 1279) for y in (0, 719)} == {(0xC0, 0x20, 0x40)}


def test_fundo_que_nao_abre_da_lugar_ao_do_fastpad():
    own, broken = (LoginScreen(1280, 720, lambda *_action: None, photo=photo) for photo in (None, b"isto nao e uma imagem"))
    own.read_background()
    broken.read_background()
    assert broken.background and pixel(broken.background, 300, 300) == pixel(own.background, 300, 300)


def test_foto_da_pessoa_ja_lida_vale_como_a_do_arquivo(tmp_path):
    screen = LoginScreen(1280, 720, lambda *_action: None)
    content = png(60, 90, 0x2040C0FF)
    (tmp_path / "foto").write_bytes(content)
    for picture in (content, str(tmp_path / "foto")):
        surface = screen._square(picture, 214)
        assert surface.get_width() == surface.get_height() and pixel(surface, 5, 5) == (0x20, 0x40, 0xC0)
    assert screen._square(b"quebrada", 214) is None and screen._square(str(tmp_path / "falta"), 214) is None


@pytest.mark.parametrize("size", [(1920, 1080), (1366, 768), (1280, 800), (2560, 1440)])
def test_linhas_do_teclado_com_a_mesma_largura_e_as_teclas_dos_cantos_alinhadas(make, size):
    screen, _actions = make(*size)
    rows = {}
    for (row, _column), cap in screen.keyboard.items().items():
        x, _y = cap.translate_coordinates(screen.keyboard, 0, 0)
        rows.setdefault(row, []).append((x, x + cap.get_allocated_width()))
    assert len({(edges[0][0], edges[-1][1]) for edges in rows.values()}) == 1
    assert (rows[2][0], rows[2][-1]) == (rows[3][0], rows[3][-1]), "?123 sob o Shift, e o Enter sob o apagar"
    assert len({end - start for row in (0, 1) for start, end in rows[row]} | {end - start for start, end in rows[2][1:-1]}) == 1
    sides = [end - start for start, end in (rows[2][0], rows[2][-1])]
    assert abs(sides[0] - sides[1]) <= 1


def test_caps_lock_aparece_so_quando_nao_ha_outra_mensagem(make):
    screen, _actions = make(caps=True)
    assert "Caps Lock ligado" in shown_texts(screen)
    screen.update(message="Senha errada", failed=True)
    assert "Senha errada" in shown_texts(screen) and "Caps Lock ligado" not in shown_texts(screen)
    screen.update(message="", failed=False, caps=False)
    assert "Caps Lock ligado" not in shown_texts(screen)
