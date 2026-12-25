# Estratégia de testes

[English](estrategia.en.md)

Como a suíte é organizada, como rodá-la sem pesar no computador e onde pôr um teste novo. Os comandos do dia a dia estão no
[CONTRIBUTING.md](../../CONTRIBUTING.md); aqui fica o porquê e o detalhe.

## Princípios

- **Um teste vale pelo comportamento que protege.** Confere o que o programa faz, nunca procura texto no código. Regras sobre a
  estrutura do código (camadas, nomes, traduções) ficam em `tests/system/`, lidas pela AST.
- **Nunca afrouxar um teste para ficar verde.** Se travar, parar e relatar.
- **Sem falso verde.** Falta de Xvfb, ou um processo que não coletou nenhum teste, conta como falha no relatório; dependência
  opcional ausente vira *skip* explícito e contado.
- **Seleção conservadora.** Na dúvida sobre o que uma mudança afeta, roda-se mais, nunca menos. A suíte completa é a
  referência e é obrigatória no fechamento de cada versão.
- **Toda correção ou função nova ganha teste;** antes de refatorar um trecho, ele é coberto por testes de comportamento.
- **O sistema real nunca é tocado:** o desenvolvedor usa a versão instalada enquanto os testes rodam.

## Qualidade de um teste

A meta não é ter menos testes, nem mais: é pegar os defeitos que importam com o menor custo razoável de manter e de rodar.
Por isso um teste que não confere nada, ou um lento rodando na hora errada, não se tolera: corrige-se, substitui-se ou muda
de perfil. Esta política vem da auditoria dos testes da beta.13.

**Sinais de teste inadequado:**

- passa mesmo com a função quebrada;
- o *mock* substitui justamente a parte que devia ser conferida;
- confere detalhe interno ou de aparência em vez do que o usuário vê e consegue fazer;
- expectativa que não corresponde mais ao programa, ou confere algo que não existe mais;
- repete outro teste com pequenas variações sem razão;
- espera fixa onde cabia esperar uma condição;
- preparação pesada repetida sem necessidade.

**Decisões sobre um teste existente:** manter (protege algo válido e está bem feito), corrigir (o cenário importa, o teste
não), consolidar (cobertura sobreposta: junta sem perder cenários), substituir (há forma mais confiável de conferir),
remover (o comportamento saiu, ou a cobertura está comprovadamente em outro teste, que se indica) ou investigar (falta
evidência). Lentidão não é motivo para remover: é motivo para tornar o teste mais barato ou rodá-lo no perfil certo.

**Quebra proposital:** para as regras críticas, quebrar de propósito o comportamento (sem deixar a mudança no código) e
conferir que algum teste falha. Foi assim que a beta.13 achou lacunas.

**Custo:** GTK, Xvfb, processos reais e o sistema só quando o comportamento depende deles. Não trocar um teste de integração
importante por um unitário artificial só para ganhar tempo.

**Teste novo** cobre um comportamento que faltava, nunca existe só para aumentar a contagem.

## Isolamento

`tests/conftest.py` é importado antes de qualquer módulo de teste e:

- aponta `HOME`, `XDG_RUNTIME_DIR`, `XDG_CONFIG_HOME` e os demais `XDG_*` para uma pasta temporária da sessão, antes de `src/`
  calcular caminhos; tira `DISPLAY` e `WAYLAND_DISPLAY`;
- confere esse isolamento a cada teste e restaura o ambiente ao fim (fixture `isolated_env`);
- compila as traduções de `po/` numa pasta da sessão e fixa `LANGUAGE=pt_BR`: as telas são conferidas como o desenvolvedor as
  vê. Teste da tela em inglês abre um processo com `LANGUAGE=en` (`tests/support/language_support.py`).

Telas só no Xvfb, por `tests/support/gui_support.py`; quem depende do gerenciador de janelas sobe um ali (Muffin ou Metacity), por
`window_support.py`. Teste com controle virtual (`uinput`) só com `GAMEPAD_TEST_UINPUT=1`.
Os padrões pessoais de `dev/local-defaults.json` não valem nos testes.

## Pastas: a pasta diz o tipo

| Pasta | Tipo | Marcador |
|---|---|---|
| `tests/unit/` | regra pura, sem GTK, processos ou esperas | `unit` |
| `tests/integration/` | threads, processos reais, arquivos com trava | `integration` |
| `tests/system/` | pacote, scripts, ferramentas, regras do código (AST) | `system` |
| `tests/gui/<área>/` | abre tela; **um arquivo por processo** | `gui` |
| `tests/hardware/` | controle virtual real | `uinput` |
| `tests/support/` | auxiliares comuns | — |

Os marcadores saem da pasta; `slow` (mais de 3 s) vai no próprio arquivo (`pytestmark`). Áreas de tela: `launcher`, `config`,
`remap`, `common` (as duas telas e os componentes) e `tools`.

**Um arquivo de tela por processo:** num processo só, os testes de tela se contaminam e a suíte trava. Por isso o
`conftest.py` só coleta um arquivo de `gui/` ou `hardware/` quando ele é passado explicitamente, e `tools/run-tests.py` roda
cada um no seu processo, em paralelo. Não trocar isso por `pytest-xdist --dist loadfile` sem provar que resolve a
contaminação.

## Perfis

`tools/run-tests.py` (a seleção está em `tools/select_tests.py`):

| Perfil | Roda | Quando |
|---|---|---|
| `--affected` | os sem tela ligados, pelos imports, ao que mudou no git; os de tela das áreas tocadas | ao desenvolver uma `feature/…`, a cada edição e commit (`--no-gui` para regra sem tela: segundos) |
| `--profile task` | todos os sem tela; os de tela das áreas tocadas | quando uma mudança ampla numa `feature/…` pede mais que o `--affected` (com `--since REF`, para contar os commits dela) |
| `full` (padrão) | tudo | antes de juntar uma `feature/…` ao desenvolvimento e ao preparar uma versão nova (`tools/tests-validate.sh`) |

- O relatório termina com "Execução completa" ou "Execução parcial" e diz o que ficou de fora: diga sempre qual perfil rodou.
- A seleção amplia na dúvida: mudança na infraestrutura dos testes, arquivo sem área ou que nenhum teste cita roda a suíte
  completa; mudança num documento público roda só o teste dos dois idiomas e dos links
  (`tests/system/test_public_docs_languages.py`), e no resto de `docs/` não roda nada.
- Fora desses dois momentos, uma seleção ampliada para a suíte completa não se roda: passe os arquivos ou pastas de
  teste ligados à mudança. O que ficou de fora é conferido antes de juntar a feature.
- `--dry-run` mostra a seleção sem rodar; `--changed ARQ...` troca o git por uma lista.
- Arquivos e pastas de `tests/` passados ao `run-tests.py` são a seleção: só eles rodam, cada arquivo de tela no seu
  processo (`python3 tools/run-limited.py python3 tools/run-tests.py ARQ_OU_PASTA...`). Não se combinam com
  `--profile`/`--affected`; um teste avulso (`ARQ::teste`) é recusado: passe o arquivo e filtre com `-- -k nome`.
- `tools/tests-validate.sh` é a validação do merge e do fechamento: sintaxe, suíte completa, e o `.deb` e o ZIP montados em pasta
  temporária.

## CPU limitada

Os testes rodam com a CPU livre menos 10%: o desenvolvedor usa o computador (às vezes joga) enquanto eles rodam.
`tools/run-limited.py` mede a cada 2 s o que os outros programas usam e ajusta o limite, imposto pelo systemd a todos os
processos do comando. Com menos de 12% da máquina livre ele recusa começar, porque os testes que medem tempo falhariam à
toa: avise e espere. Se a CPU faltar no meio, o `run-tests.py` repete sozinhos, no fim, os processos que falharam com
menos de 12%: vale o segundo resultado, e o relatório os lista em "Repetidos por falta de CPU". Rode a suíte e tudo o que for pesado por ele.

## Esperas

- Esperar por condição: `gui_support.wait_shown(janela)` (a janela apareceu e o tamanho parou de mudar), `pump_until(condição)`
  ou `wait_for(condição)`.
- Espera fixa só para conferir que algo **não** acontece, ou quando o intervalo é o que se mede.

## Onde pôr um teste novo

1. Escolha a pasta pelo tipo (tabela acima); teste de tela vai na área dele.
2. Nome pela função (`test_launcher_focus.py`), nunca pela versão; nomes não se repetem entre pastas.
3. Arquivo novo em `src/` precisa de área em `SRC_AREAS` (`tools/select_tests.py`; um teste confere). Teste de tela que importa
   um módulo precisa estar numa área dele.
4. Tela nova entra em `tests/gui/common/test_focus_navigator_gui.py`, que confere que todo item é alcançável pelo controle.
