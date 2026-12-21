# F14 · Aparecer como aplicativo nos monitores de sistema

[English](monitores-de-sistema.en.md)

Anotado em 2026-12-20, **sem urgência**: no Mission Center, o launcher aparece só como um processo `python3`, e não em
"Aplicativos". É só a exibição; o funcionamento não muda.

- **Causa, lida no [código do Mission Center](https://gitlab.com/mission-center-devs/app-detection)** (versão do repositório,
  que pode diferir da 1.2.0 instalada). Ele reconhece um aplicativo de duas formas, e o nosso não atende a nenhuma:
  - pelo executável do `.desktop`: o nosso aponta para um script em `/usr/bin`, e o processo real é `/usr/bin/python3.12`;
  - pelo nome da unidade do systemd, `app-<id do .desktop>.service` (ou `.scope`): a nossa é `fastpad.service`.
  Atalhos com `NoDisplay=true`, como o da inicialização automática, são ignorados.
- **Primeiro passo, pedido pelo desenvolvedor:** estudar como outros programas resolvem isso, em especial os feitos em Python
  e os que rodam como serviço, e como outros monitores de sistema reconhecem aplicativos.
- **Caminho possível, não testado:** renomear a unidade para `app-<id>.service`, com os hifens do id escritos como `\x2d`.
- **A resolver:** migrar o serviço antigo na instalação e na atualização; o nome exibido (hoje só há o atalho "FastPad -
  Configurações"); os aplicativos abertos pelo launcher que ficam na mesma unidade, que provavelmente contariam
  como consumo dele; e as configurações abertas pelo menu, que rodam fora da unidade.
