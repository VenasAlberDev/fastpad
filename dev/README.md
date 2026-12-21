# Padrões locais de desenvolvimento

[English](README.en.md)

Sem `config.json`, o aplicativo começa vazio: nenhum aplicativo, nenhuma tecla global e log detalhado
desligado. Para ter outros padrões ao rodar a partir do código-fonte, copie
`local-defaults.example.json` para `local-defaults.json` e edite.

- `local-defaults.json` é ignorado pelo git e não entra no pacote nem no ZIP.
- Só vale na árvore de código-fonte e só quando não existe `~/.config/fastpad/config.json`
  (e em Remapear → restaurar padrão, para a tecla global).
- Aceita qualquer chave do `config.json`. `148` é a tecla NitroSense.
- A variável `FASTPAD_LOCAL_DEFAULTS` aponta outro arquivo; vazia, desliga (é o que os testes usam).
