"""A chave da escala própria de cada tela, sobre um `gsettings` de mentira: o do sistema nunca é lido nem mudado."""
from __future__ import annotations

import threading

import pytest

from display_support import laptop, laptop_only, place, state, tv
from system.displays import experimental, muffin, rules, service
from system.displays.experimental import FEATURE, SettingsError

PROGRAM = '''#!/bin/sh
folder=$(dirname "$0")
[ "$2 $3" = "org.cinnamon.muffin experimental-features" ] && [ -f "$folder/value" ] || { echo "No such schema" >&2; exit 1; }
case "$1" in
    get) cat "$folder/value" ;;
    set) [ -f "$folder/locked" ] || printf '%s\\n' "$4" > "$folder/value" ;;
esac
'''


@pytest.fixture
def settings(tmp_path, monkeypatch):
    """O arquivo com o valor, como o `gsettings` o escreve."""
    program = tmp_path / "gsettings"
    program.write_text(PROGRAM)
    program.chmod(0o755)
    monkeypatch.setenv("PATH", f"{tmp_path}:/usr/bin:/bin")
    monkeypatch.delenv("FASTPAD_NO_GSETTINGS", raising=False)
    (tmp_path / "value").write_text("@as []\n")
    return tmp_path / "value"


def test_liga_e_desliga(settings):
    assert experimental.own_scale_enabled() is False
    experimental.set_own_scale(True)
    assert (experimental.own_scale_enabled(), settings.read_text()) == (True, f"['{FEATURE}']\n")
    experimental.set_own_scale(False)
    assert experimental.own_scale_enabled() is False


def test_as_outras_opcoes_da_lista_continuam(settings):
    settings.write_text("['scale-monitor-framebuffer']\n")
    experimental.set_own_scale(True)
    assert settings.read_text() == f"['scale-monitor-framebuffer', '{FEATURE}']\n"
    experimental.set_own_scale(False)
    assert settings.read_text() == "['scale-monitor-framebuffer']\n"


def test_sem_a_opcao_no_sistema_nao_ha_chave(settings, monkeypatch):
    settings.unlink()
    assert experimental.own_scale_enabled() is None
    with pytest.raises(SettingsError, match="No such schema"):
        experimental.set_own_scale(True)
    monkeypatch.setenv("PATH", "/nada")
    assert experimental.own_scale_enabled() is None


def test_valor_que_nao_ficou_e_um_erro(settings):
    settings.with_name("locked").touch()
    with pytest.raises(SettingsError):
        experimental.set_own_scale(True)


def test_valor_que_nao_se_entende_nao_e_sobrescrito(settings):
    settings.write_text("uint32 3\n")
    assert experimental.own_scale_enabled() is None
    with pytest.raises(SettingsError):
        experimental.set_own_scale(True)
    assert settings.read_text() == "uint32 3\n"


class Muffin:
    """O de mentira: segue o valor gravado e, ao vê-lo mudar, volta ao conjunto que tem guardado: só o notebook."""

    def __init__(self, layout):
        self.layout, self.own, self.asked, self.refuses = layout, experimental.own_scale_enabled(), [], False

    def read(self):
        if experimental.own_scale_enabled() != self.own:
            self.own, self.layout = not self.own, laptop_only().layout
        return state(laptop(), tv(), layout=self.layout, same_scale=not self.own,
                     layout_mode=rules.LAYOUT_ENLARGED if self.own else rules.LAYOUT_PHYSICAL)

    def apply(self, layout, _serial):
        if self.refuses:
            raise muffin.DisplayError(muffin.REFUSED, "não")
        self.asked.append(layout)


@pytest.fixture
def switch(settings, monkeypatch):
    """Troca a opção pelo serviço, sobre esse Muffin, e devolve o erro."""
    fake = Muffin((place("eDP-1-1", "1920x1080@144.0"), place("HDMI-0", "3840x2160@60.0", x=1920, primary=False)))
    monkeypatch.setattr(service.muffin, "read", lambda: fake.read())
    monkeypatch.setattr(service.muffin, "apply", fake.apply)
    monkeypatch.setattr(service, "SWITCH_S", 0.3)

    def run(enabled):
        done, answers = threading.Event(), []
        service.DisplayService(lambda function: function()).set_own_scale(
            enabled, lambda error: (answers.append(error), done.set()))
        assert done.wait(5)
        return answers[0]
    run.muffin = fake
    return run


def test_o_conjunto_que_so_valia_agora_nao_se_perde_ao_trocar_a_opcao(switch):
    before = switch.muffin.layout
    assert (switch(True), switch.muffin.asked) == ("", [before])


def test_o_que_o_muffin_ja_manteve_nao_e_pedido_de_novo(switch):
    switch.muffin.layout = laptop_only().layout
    assert (switch(True), switch.muffin.asked) == ("", [])


def test_a_opcao_vale_mesmo_se_as_telas_nao_puderem_ser_repostas(switch, monkeypatch):
    switch.muffin.refuses = True
    assert (switch(True), experimental.own_scale_enabled()) == ("", True)
    frozen = switch.muffin.read()
    monkeypatch.setattr(service.muffin, "read", lambda: frozen)          # um Muffin que não segue a opção
    assert (switch(False), experimental.own_scale_enabled(), switch.muffin.asked) == ("", False, [])
