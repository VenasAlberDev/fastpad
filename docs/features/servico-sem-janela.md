# F15 · Serviço em segundo plano sem janela

[English](servico-sem-janela.en.md)

**Proposta, não certeza** (desenvolvedor, 2026-12-20): experimentar **em outra branch** e só adotar se a troca valer a pena, porque hoje o launcher está
muito responsivo.

- **Hoje:** o monitor roda desde o login, detecta os controles, escuta os atalhos e também desenha a janela do Launcher. As
  configurações são outro processo.
- **Experimento:** o serviço fica sem GTK, e a janela do Launcher passa a abrir em um processo separado.
- **Ganho esperado:** serviço mais leve (hoje cerca de 79 MB de memória residente, medidos uma vez), janela que não derruba o
  serviço se travar e aplicativo com identidade própria (ajuda o [F14](monitores-de-sistema.md)).
- **Custo esperado:** abrir mais devagar, porque o Python e o GTK carregariam a cada abertura.
- **O que decide:** medir, antes e depois, o tempo entre o atalho (ou a conexão do controle) e a janela pronta para uso, além
  da memória. Combinar com o desenvolvedor o atraso aceitável antes de começar.
- **Relação com o [F11](energia-bloqueio-e-login.md):** o serviço da tela de login seria **outro** serviço, porque roda antes de existir a sessão do usuário
  e com outros privilégios. Os dois poderiam usar o mesmo código de leitura do controle (`devices/` e `input/`); estudar
  juntos para não criar duas leituras.
