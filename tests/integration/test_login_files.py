"""O fundo e a foto copiados para a tela de login: chegam, somem quando a pessoa os retira, e nada estranho é aceito de lá."""
import getpass
import os

import pytest

from system import login_files
from system.login_files import BACKGROUND, FACE
from system.sounds import SoundPlayer

ME = getpass.getuser()


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("FASTPAD_SYSTEM_ROOT", str(tmp_path / "raiz"))
    monkeypatch.setenv("HOME", str(tmp_path / "casa"))
    login_files.folder(ME).mkdir(parents=True)
    (tmp_path / "casa").mkdir()
    return tmp_path / "casa"


def test_o_escolhido_chega_e_o_retirado_some(home):
    photo = home / "foto.png"
    photo.write_bytes(b"fundo")
    (home / ".face").write_bytes(b"rosto")
    login_files.publish(str(photo), 85)
    assert (login_files.published(ME, BACKGROUND), login_files.published(ME, FACE)) == (b"fundo", b"rosto")
    assert (login_files.folder(ME) / FACE).stat().st_mode & 0o777 == 0o644
    (home / ".face").unlink()
    login_files.publish("", 85)
    assert [path.name for path in login_files.folder(ME).iterdir()] == ["volume"]


def test_fundo_num_disco_desconectado_continua_valendo(home):
    photo = home / "foto.png"
    photo.write_bytes(b"fundo")
    login_files.publish(str(photo), 85)
    photo.unlink()
    login_files.publish(str(photo), 85)
    assert login_files.published(ME, BACKGROUND) == b"fundo"


def test_sem_a_tela_de_login_instalada_nada_e_criado(home):
    login_files.folder(ME).rmdir()
    login_files.publish("", 85)
    assert not login_files.folder(ME).exists()


def test_so_um_arquivo_comum_da_propria_pessoa_e_aceito(home, monkeypatch):
    place = login_files.folder(ME)
    (home / "alheio").write_bytes(b"segredo")
    (place / FACE).symlink_to(home / "alheio")
    os.mkfifo(place / BACKGROUND)                   # ler um cano prenderia a tela de login
    assert login_files.published(ME, FACE) is None and login_files.published(ME, BACKGROUND) is None
    (place / FACE).unlink()
    (place / FACE).write_bytes(b"x" * 11)
    assert login_files.published(ME, FACE)
    monkeypatch.setattr(login_files, "LARGEST", 10)
    assert login_files.published(ME, FACE) is None
    monkeypatch.undo()
    assert login_files.published("usuario-que-nao-existe", FACE) is None


def test_arquivo_de_outro_dono_e_recusado(home):
    place = login_files.folder(ME)
    (place / FACE).write_bytes(b"rosto")
    assert login_files._read(place / FACE, owner=os.getuid() + 1) is None


def test_a_assinatura_muda_com_a_imagem_com_a_foto_e_com_a_instalacao(home):
    seen = [login_files.signature("", 85)]
    (home / ".face").write_bytes(b"rosto")
    seen.append(login_files.signature("", 85))
    seen.append(login_files.signature(str(home / "foto.png"), 85))
    login_files.folder(ME).rmdir()
    seen.append(login_files.signature(str(home / "foto.png"), 85))
    assert len(set(seen)) == 4 and seen[-1] == login_files.signature(str(home / "foto.png"), 85)


@pytest.mark.parametrize("volume, expected", [(40, (True, 40)), (0, (False, 10))])
def test_o_volume_da_pessoa_chega_a_tela_de_login(home, volume, expected):
    before = login_files.signature("", 85)
    login_files.publish("", volume)
    player = SoundPlayer()
    player.configure(login_files.sound_settings(ME))
    assert (player.enabled, player.volume) == expected and login_files.signature("", volume) != before


@pytest.mark.parametrize("content", [None, b"", b"alto", b"\xff", b"9" * 5000])
def test_sem_volume_publicado_ou_com_um_estragado_vale_o_padrao(home, content):
    if content is not None:
        (login_files.folder(ME) / "volume").write_bytes(content)
    assert login_files.sound_settings(ME) == {}
