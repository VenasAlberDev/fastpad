# F9 · Gerenciador de arquivos

[English](gerenciador-de-arquivos.en.md)

Refazer o design da tela "Procurar arquivo...".

Relato de 2026-12-19, na beta.7: "Pasta acima" aparece como um ícone igual aos outros e se confunde com eles. A tela é a
mesma grade da escolha do ícone (`src/ui/config/icon_picker.py`).

- Primeiro passo, pedido pelo desenvolvedor: buscar referências de design na internet e salvar as imagens em
  `.claude/imagens_claude/` (fora do git). **Ainda não feito.**
- "Pasta acima" precisa ficar separada da grade e visualmente diferente dos arquivos e das pastas.

Relato de 2026-12-22, no modo mouse: a janela "Escolher script" (`src/ui/config/file_picker.py`), uma lista simples de nome e
tipo, "é bem ruim e precisa ser retrabalhada". O redesenho vale para as duas telas, de preferência com um componente só, que
funcione pelo controle e pelo mouse.
