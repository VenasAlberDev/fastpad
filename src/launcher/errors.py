"""Erros do Launcher com mensagem para o usuário."""


class StartupError(RuntimeError):
    """An expected startup or environment problem with a user-facing message."""
