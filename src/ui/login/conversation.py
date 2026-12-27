"""A conversa entre a tela e quem autentica (`service`, ver `lightdm.py`): quem está escolhido, o que falta responder e
quando a sessão abre. A senha fica só em `typed`, até ser entregue, e nunca vai para o log.
"""
from __future__ import annotations

import logging

from i18n import _
from system import last_login, login_files
from .screen import Person

LOG = logging.getLogger("fastpad.login")


class Conversation:
    """`screen`: a `LoginScreen`, cujo `on_action` é o `act` daqui. `done()`: a sessão abriu, a tela pode sair. `leave()`:
    pediram a tela do sistema; sem ela, o botão não aparece."""

    def __init__(self, service, done, leave=None):
        self.service, self.done, self.leave, self.screen = service, done, leave, None
        self.typed, self.showing = "", False
        self.prompt = None                  # (texto, secreta) à espera de resposta, ou None
        self.waiting = None                 # a resposta dada antes de o LightDM perguntar
        self.failure = ""                   # o que ele explicou antes de recusar
        self.answered = False               # ele já ouviu a pessoa desde o último `_begin`
        self.ended = None                   # aceitou (True) ou recusou (False) sem perguntar nada: falta a pessoa confirmar
        self.opened, self.options = "", []
        service.on_prompt, service.on_message, service.on_complete = self._prompted, self._told, self._completed
        self.users = service.users()
        self.sessions = service.sessions()
        self.other = service.allows_other() or not self.users
        logins = [user.login for user in self.users]
        remembered = (last_login.read(original=True),) if leave else ()     # a selecionada na tela que estava aberta
        wanted = next((name for name in (service.suggested_user(), *remembered, last_login.read()) if name in logins), "")
        self.person = logins.index(wanted) if wanted else 0

    # --- começo -------------------------------------------------------------------------------------------------
    def start(self, screen, **state):
        self.screen = screen
        people = [Person(user.name, login_files.published(user.login, login_files.FACE) or user.picture) for user in self.users]
        if self.other:
            people.append(Person(_("Other user")))
        screen.update(people=tuple(people), person=self.person, original=self.leave is not None, **state)
        self._choose_session(self._usual_session())
        self._begin()

    @property
    def login(self):
        """O nome do escolhido; "" para quem vai escrever o próprio."""
        return self.users[self.person].login if self.person < len(self.users) else ""

    def _begin(self, message="", failed=False):
        self._forget()
        self.prompt = self.waiting = self.ended = None
        self.failure, self.answered = "", False
        self.screen.update(busy=False, message=message, failed=failed)
        self._show()
        self.service.authenticate(self.login)

    def _usual_session(self):
        keys = [session.key for session in self.sessions]
        own = self.users[self.person].session if self.login else ""
        return next((key for key in (own, self.service.default_session(), *keys) if key in keys), "")

    def _choose_session(self, key):
        self.session = key
        self.screen.update(session=next((session.name for session in self.sessions if session.key == key), ""))

    # --- o que a pessoa faz ----------------------------------------------------------------------------------------
    def act(self, name, value):
        if self.screen.state.busy:
            return
        getattr(self, f"_on_{name}")(value)

    def _on_type(self, text):
        self.typed += text
        self._typed()

    def _on_erase(self, _value):
        self.typed = self.typed[:-1]
        self._typed()

    def _on_reveal(self, _value):
        self.showing = not self.showing
        self._show()

    def _on_enter(self, _value):
        answer = self.typed
        if self.ended:
            self._open_session()
            return
        if self.ended is False:
            self._begin()
            if not answer:
                return
        self._forget()
        self.screen.update(busy=True, message="", failed=False)
        self._show()
        if self.prompt is None:
            self.waiting = answer
        else:
            self._answer(answer)

    def _on_person(self, index):
        if index == self.person:
            return
        self.person = index
        self.screen.update(person=index)
        self.service.cancel()
        self._choose_session(self._usual_session())
        self._begin()

    def _on_session(self, _value):
        self._open("session", _("Session"), [(session.name, session.key) for session in self.sessions])

    def _on_power(self, _value):
        names = {"suspend": _("Suspend"), "restart": _("Restart"), "shutdown": _("Shut down")}
        self._open("power", _("Power"), [(names[name], run) for name, run in self.service.power_actions().items()])

    def _on_original(self, _value):
        self._forget()
        self.leave()

    def _on_close(self, _value):
        self.screen.update(choices=())

    def _on_choice(self, index):
        chosen = self.options[index][1]
        self.screen.update(choices=())
        if self.opened == "session":
            self._choose_session(chosen)
            return
        try:
            chosen()
        except Exception as exc:
            LOG.error("Power action refused: %s", exc)
            self.screen.update(message=_("The system refused it."), failed=True)

    def _open(self, kind, title, options):
        if options:
            self.opened, self.options = kind, options
            self.screen.update(choices=tuple(text for text, _value in options), choices_title=title)

    # --- o que está escrito -----------------------------------------------------------------------------------------
    def _typed(self):
        self.screen.update(message="", failed=False)
        self._show()

    def _show(self):
        plain = self.showing or (self.prompt is not None and not self.prompt[1])      # o nome da pessoa não é segredo
        self.screen.update(typed=len(self.typed), revealed=self.typed if plain else None)

    def _forget(self):
        self.typed, self.showing = "", False

    # --- o que o LightDM diz -----------------------------------------------------------------------------------------
    def _answer(self, answer):
        self.prompt, self.answered = None, True
        self.service.respond(answer)

    def _prompted(self, text, secret):
        self.prompt = text, secret
        if self.waiting is not None:
            answer, self.waiting = self.waiting, None
            self._answer(answer)
            return
        usual = secret and text.strip().rstrip(":").casefold() in ("password", "senha", _("Password").casefold())
        changes = {} if usual else {"message": text.strip()}        # um código, ou o nome: a pessoa precisa saber o quê
        self.screen.update(busy=False, **changes)
        self._show()

    def _told(self, text, is_error):
        if is_error:
            self.failure = text.strip()
        self.screen.update(message=text.strip(), failed=is_error)

    def _completed(self, accepted):
        if not accepted:
            LOG.info("Authentication refused")
        if not self.answered and not (accepted and self.waiting is not None):
            # Recomeçar sozinho seria recusado outra vez, sem fim; entrar sozinho, voltar à sessão de que a pessoa acabou de sair.
            self.ended, self.prompt, self.waiting = accepted, None, None
            if not accepted:
                self.screen.update(busy=False, message=self.failure or _("The system refused it."), failed=True)
            elif not self.screen.state.failed:      # o aviso de que a sessão não abriu fica
                self.screen.update(message=_("No password needed. Press Enter to log in."))
        elif accepted:
            self._open_session()
        else:
            self._begin(self.failure or _("Wrong password. Try again."), failed=True)

    def _open_session(self):
        self.screen.update(busy=True, message=_("Welcome"), failed=False)
        if self.login:
            last_login.write(self.login)
            if self.leave is not None:
                last_login.write(self.login, original=True)
        if self.service.start(self.session):
            self.done()
        else:
            self._begin(_("The session could not be opened."), failed=True)
