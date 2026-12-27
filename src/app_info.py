"""Fonte única do nome e da versão do aplicativo."""

APP_NAME = "FastPad"
# A versão oficial, que muda só no fechamento. Instalada de outro commit, a cópia leva a versão em andamento, a branch e
# o commit (tools/build-version.sh), por exemplo 1.3.0~sons.412.241e9e7. No .deb, a beta vira 1.0.0~beta.N
# (com "-" o dpkg a consideraria maior que a 1.0.0).
APP_VERSION = "1.3.0b"
# A versão em andamento, que muda ao abrir a seguinte. Só o tools/build-version.sh a lê.
NEXT_VERSION = "1.3.0"
