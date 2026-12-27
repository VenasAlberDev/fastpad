"""A conversa entre a tela de bloqueio e o bloqueio original (`original_lock.py`): a senha é escrita direto no campo dele.

Aqui só ficam os caracteres que vieram desta tela, para mostrá-los se a pessoa pedir, e nunca vão para o log. Os do teclado
físico chegam ao original sem passar por aqui: deles só se sabe quantos são.
"""
from __future__ import annotations

import time

from i18n import _
from .typed_view import MASK

ERROR_SECONDS = 1.0                     # o erro fica pelo menos isso, mesmo que já estejam digitando


class LockConversation:
    """`screen`: a `LoginScreen`, cujo `on_action` é o `act` daqui.
    As falhas do original (`NotThere`) sobem para quem chama."""

    def __init__(self, original):
        self.original, self.screen = original, None
        self.known = []                     # cada caractere do campo; None: digitado no teclado físico
        self.showing = False
        self.wanted = False                 # confirmar assim que o original pedir a senha
        self.reading = None
        self.error, self.error_since = "", 0.0          # o que está à vista: o original às vezes o mostra por um instante só
        self.last_error, self.tried = "", False         # o texto na última leitura; houve uma conferência desde então

    def start(self, screen, **state):
        self.screen = screen
        screen.update(session=_("Switch user") if self.original.can_switch else "", power=False, **state)
        self.refresh()

    # --- o que a pessoa faz ----------------------------------------------------------------------------------------
    def act(self, name, value):
        action = getattr(self, f"_on_{name}", None)
        if action is None:
            return
        self.refresh()                      # o que o teclado físico escreveu desde a última leitura
        if self.reading.busy or self.wanted:
            return
        action(value)
        self.refresh()

    def _on_type(self, text):
        self.original.insert(text)
        self.known.append(text)
        self.error = ""

    def _on_erase(self, _value):
        self.original.erase()
        del self.known[-1:]
        self.error = ""

    def _on_reveal(self, _value):
        self.showing = not self.showing

    def _on_enter(self, _value):
        if self.reading.awake:
            self._confirm()
        elif self.reading.typed:
            self.wanted = True              # acordando: o original ainda não perguntou
        # dormindo e sem nada escrito, o botão só acorda: não é uma senha vazia

    def _on_session(self, _value):
        self.original.switch_user()

    def _confirm(self):
        self.wanted = self.showing = False
        self.original.confirm()

    # --- o que o original mostra -------------------------------------------------------------------------------------
    def refresh(self):
        now = self.reading = self.original.read()
        changes = {}
        if now.typed > len(self.known):
            self.known += [None] * (now.typed - len(self.known))
            changes["family"] = ""          # alguém digita no teclado físico: o da tela sai, como no login
        emptied = now.awake and not now.typed and len(self.known) > 1       # de uma vez: ele foi conferir
        del self.known[now.typed:]
        if self.wanted and now.awake and not now.busy:
            self._confirm()
            now = self.reading = self.original.read()
            del self.known[now.typed:]
        if not now.awake:
            self.showing = False
        self._follow_error(now, emptied)
        failed = bool(self.error)
        self.screen.update(
            typed=now.typed, revealed="".join(MASK if each is None else each for each in self.known) if self.showing else None,
            busy=(now.busy or self.wanted) and not failed, failed=failed, message=self.error if failed else now.info or now.caps, **changes)

    def _follow_error(self, now, emptied):
        """O original apaga o texto ao conferir e o escreve ao recusar: o mesmo texto depois de uma conferência é outro erro."""
        moment = time.monotonic()
        if now.error and (self.tried or emptied or now.error != self.last_error):
            self.error, self.error_since, self.tried = now.error, moment, False
        elif (now.busy or emptied) and not now.error:
            self.tried, self.error = True, ""
        elif now.typed and moment - self.error_since >= ERROR_SECONDS:
            self.error = ""                 # voltaram a digitar
        self.last_error = now.error
