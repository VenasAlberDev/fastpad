#!/usr/bin/env python3
"""Ponto de entrada da tela de login: roda como o usuário do LightDM, antes de haver sessão.

`--ready ARQUIVO`: cria o arquivo quando a tela aparece. Quem abre este programa (`resources/setup/login-screen.sh`)
usa isso, e o código de saída, para voltar à tela de login original se esta falhar.
`--over PID --taken ARQUIVO`: a original está aberta, nesse processo; espera um botão do controle, cria o arquivo e só então a
fecha e entra no lugar dela. `--back`: ela está voltando, e a nossa imagem se apaga sobre ela. O código de saída 10 pede a original de volta.
"""
from __future__ import annotations

import argparse
import logging
import signal
import sys
from pathlib import Path

LOG = logging.getLogger("fastpad.login")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--ready", type=Path)
    parser.add_argument("--over", type=int)
    parser.add_argument("--taken", type=Path)
    parser.add_argument("--back", action="store_true")
    options = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, stream=sys.stderr, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        from ui.login.window import LoginWindow
        from ui.login.lightdm import Service
        from ui.login.takeover import Takeover
        service = Service()
        before = Takeover(options.over, options.taken.touch, options.back).run() if options.over else None
        service.connect()
        window = LoginWindow(service, on_ready=options.ready.touch if options.ready else None, before=before)
    except Exception:
        LOG.exception("The login screen could not open")
        return 1
    signal.signal(signal.SIGTERM, lambda *_signal: window.close())
    return window.run()


if __name__ == "__main__":
    sys.exit(main())
