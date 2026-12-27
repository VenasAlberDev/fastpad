"""O LightDM visto pela tela de login: usuários, sessões, autenticação e desligar. Quem confere a senha é ele (PAM)."""
from __future__ import annotations

import logging

from ..gtk import load_lightdm
from .lightdm_types import Session, User

LightDM = None                  # carregada ao criar o `Service`: o módulo abre também onde ela não está instalada
LOG = logging.getLogger("fastpad.login")


class Service:
    """OSError em `connect` se o LightDM não responder. Os avisos chegam por `on_prompt(texto, secreta)`,
    `on_message(texto, é erro)` e `on_complete(aceito)`."""

    def __init__(self):
        """ValueError sem a biblioteca do LightDM."""
        global LightDM
        LightDM = load_lightdm()
        self.on_prompt = self.on_message = self.on_complete = lambda *_args: None
        self._greeter = LightDM.Greeter()
        self._greeter.connect("show-prompt", lambda _greeter, text, kind: self.on_prompt(
            text, kind == LightDM.PromptType.SECRET))
        self._greeter.connect("show-message", lambda _greeter, text, kind: self.on_message(
            text, kind == LightDM.MessageType.ERROR))
        self._greeter.connect("authentication-complete", lambda greeter: self.on_complete(greeter.get_is_authenticated()))

    def connect(self):
        try:
            self._greeter.connect_to_daemon_sync()
        except Exception as exc:
            raise OSError(str(exc)) from exc

    def users(self):
        if self._greeter.get_hide_users_hint():
            return []
        return [User(user.get_name(), user.get_display_name() or user.get_name(), user.get_image() or "",
                     user.get_session() or "") for user in LightDM.UserList.get_instance().get_users()]

    def allows_other(self):
        """Há quem entre sem estar na lista: escreve o próprio nome."""
        return self._greeter.get_hide_users_hint() or self._greeter.get_show_manual_login_hint()

    def suggested_user(self):
        return self._greeter.get_select_user_hint() or ""

    def sessions(self):
        return [Session(session.get_key(), session.get_name()) for session in LightDM.get_sessions()]

    def default_session(self):
        return self._greeter.get_default_session_hint() or ""

    def authenticate(self, login):
        """`login` vazio: o LightDM pergunta o nome."""
        self._greeter.authenticate(login or None)

    def respond(self, text):
        self._greeter.respond(text)

    def cancel(self):
        if self._greeter.get_in_authentication():
            self._greeter.cancel_authentication()

    def start(self, session):
        """Abre a sessão da pessoa aceita; False se o LightDM não conseguir."""
        try:
            return self._greeter.start_session_sync(session or None)
        except Exception as exc:
            LOG.error("Could not start the session: %s", exc)
            return False

    def power_actions(self):
        """Nome -> função, só as que o sistema permite agora."""
        actions = {"suspend": (LightDM.get_can_suspend, LightDM.suspend), "restart": (LightDM.get_can_restart, LightDM.restart),
                   "shutdown": (LightDM.get_can_shutdown, LightDM.shutdown)}
        return {name: run for name, (allowed, run) in actions.items() if allowed()}
