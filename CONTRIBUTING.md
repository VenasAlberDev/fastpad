# Contribuir

[English](CONTRIBUTING.en.md)

O código (comentários e docstrings) é em português; o texto que aparece ao usuário é escrito em inglês e traduzido. Os
documentos públicos existem nos dois idiomas: cada `NOME.md` em português tem um `NOME.en.md` em inglês ao lado.
Comece pela [documentação](docs/README.md): a [visão geral](docs/architecture/visao-geral.md) diz que módulo faz o quê,
e as [decisões](docs/architecture/decisoes.md) dizem por que algo é como é.

## Tradução

- Todo texto que aparece ao usuário vai em `_("inglês")` (`from i18n import _`), com marcadores e nunca concatenado:
  `_("Open {name}?").format(name=nome)`. Nomes gravados no JSON e mensagens de log ficam fora.
- Depois de mudar textos: `python3 tools/translations.py update` e traduza o que ficou vazio no `po/pt_BR.po`;
  `python3 tools/translations.py check` aponta o que falta. O `.mo` é gerado na instalação e não vai para o git.

## Documentos

- Um documento público muda nos dois idiomas, no mesmo commit. Os links de um documento inglês apontam para os
  documentos ingleses.
- `tests/system/test_public_docs_languages.py` confere que cada documento público tem as duas versões e que os links
  levam a arquivos que existem.

## Camadas

Os módulos ficam em `src/` e são importados de lá (`from config.store import STORE`). Quem pode importar quem está na
[visão geral](docs/architecture/visao-geral.md) e é conferido por `tests/system/test_dependency_rules.py`; um arquivo
novo em `src/` entra nessa tabela. Só `config/store.py` lê e grava o `config.json`; mudar o formato dele exige
migração e testes.

## Testes

- Toda correção ou função nova ganha teste, que confere comportamento (não procura texto no código). Onde pôr cada teste
  e os perfis estão na [estratégia de testes](docs/testing/estrategia.md).
- Os testes de tela rodam só num `Xvfb`, com `HOME` e `XDG_RUNTIME_DIR` isolados: não tocam a sua configuração nem a
  sua tela. Os que criam um controle virtual (`uinput`) só rodam com `GAMEPAD_TEST_UINPUT=1`.
- Comandos:

```bash
python3 -m pytest                                  # só os testes sem tela, rápido
python3 tools/run-tests.py --affected              # o que depende do que mudou no git
python3 tools/run-tests.py -j 8                    # a suíte completa
tools/tests-validate.sh                            # sintaxe, suíte completa, .deb e ZIP temporários
```

`tools/run-limited.py COMANDO` roda o comando deixando parte da CPU livre, para usar o computador enquanto os testes
rodam.

## Padrões locais

Para rodar a partir do código-fonte com outros padrões que os de uma instalação nova, veja o
[dev/README.md](dev/README.md).
