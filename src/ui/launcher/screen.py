"""As abas da barra do Launcher. Para acrescentar uma: uma subclasse de `Screen` num módulo próprio e uma linha em `SCREENS`."""
from __future__ import annotations

from i18n import _


class Screen:
    """Uma aba: o que a barra mostra dela e o que ela faz com as direções e os botões.

    O Launcher cuida da barra, dos botões do canto, das Configurações e de sair; o resto é da aba em uso.
    `launcher` é o `ControllerDialog`.
    """
    id = ""                 # único entre as abas
    icon = ""               # nome do tema, sem "-symbolic" (ui/common/tab_icons.py)
    mode = "picker"         # o que os botões fazem nela (`launcher/rules.py`, TAB_MODES)

    def __init__(self, launcher):
        self.launcher = launcher

    def title(self) -> str:
        raise NotImplementedError

    def build(self):
        """O conteúdo. Chamado na primeira vez em que a aba aparece e quando o Launcher se refaz."""
        raise NotImplementedError

    def can_focus(self) -> bool:
        """Há o que selecionar? Sem nada, a seleção vai para a engrenagem."""
        return True

    def set_focused(self, focused: bool) -> None:
        """A seleção entrou na aba ou saiu dela, para os botões do canto."""

    def shown(self) -> None:
        """A aba apareceu, com o conteúdo já pronto."""

    def hidden(self) -> None:
        """Outra aba tomou o lugar desta."""

    def move(self, direction: str) -> bool:
        """"up", "down", "left" ou "right". False: não usou; para cima, então, leva aos botões do canto."""
        return False

    def perform(self, action: str) -> bool:
        """"confirm", "edit", "close" ou "back". False: não usou; o Launcher faz o que faria no menu rápido."""
        return False

    def hint(self, mode: str) -> str | None:
        """Legenda dos botões, no modo de entrada atual (`input.mode`). None: a do menu rápido."""
        return None


def _set_away(widget, away):
    """Com a seleção nos botões do canto, o item escolhido da aba fica só marcado."""
    if widget is not None:
        context = widget.get_style_context()
        (context.add_class if away else context.remove_class)("away")


class QuickMenu(Screen):
    """Os cartões (picker.py) e, acima deles, as categorias (categories.py)."""
    id, icon = "quick-menu", "starred"

    def title(self):
        return _("Quick menu")

    def build(self):
        return self.launcher.build_quick_menu()

    def can_focus(self):
        return bool(self.launcher.card_indices)

    def shown(self):
        self.launcher.start_cards()

    def hidden(self):
        self.launcher.stop_cards()

    def perform(self, action):
        """Sem cartões à vista, abrir, editar e fechar não têm sobre o que agir."""
        return action in ("confirm", "edit", "close") and not self.launcher.card_indices


class ProgramsScreen(Screen):
    id, icon, mode = "programs", "view-app-grid", "programs"

    def title(self):
        return _("All applications")

    def build(self):
        return self.launcher.build_programs()

    def set_focused(self, focused):
        _set_away(self.launcher.programs_view, not focused)

    def shown(self):
        self.launcher.show_programs()

    def hidden(self):
        self.launcher.leave_programs()

    def move(self, direction):
        return self.launcher.move_in_programs(direction) or direction != "up"

    def hint(self, _mode):
        return self.launcher.programs_hint_text()


class WindowsScreen(Screen):
    id, icon, mode = "windows", "focus-windows", "windows"

    def title(self):
        return _("Windows")

    def build(self):
        return self.launcher.build_windows()

    def set_focused(self, focused):
        _set_away(self.launcher.windows_box, not focused)

    def shown(self):
        self.launcher.show_windows()

    def hidden(self):
        self.launcher.leave_windows()

    def move(self, direction):
        return self.launcher.move_in_windows(direction) or direction != "up"

    def hint(self, _mode):
        return self.launcher.windows_hint_text("windows")


class UsageScreen(Screen):
    """O uso do sistema (usage.py). Mede apenas enquanto a aba está à vista."""
    id, icon, mode = "usage", "power-profile-performance", "usage"

    def title(self):
        return _("System usage")

    def build(self):
        return self.launcher.build_usage()

    def set_focused(self, focused):
        _set_away(self.launcher.usage_view, not focused)

    def shown(self):
        self.launcher.show_usage_tab()

    def hidden(self):
        self.launcher.leave_usage()

    def move(self, direction):
        return self.launcher.move_in_usage(direction) or direction != "up"

    def perform(self, action):
        return self.launcher.usage_action(action)

    def hint(self, _mode):
        return self.launcher.usage_hint_text()


class LevelsScreen(Screen):
    """O brilho, o som e os monitores (levels.py). Lê o sistema apenas enquanto a aba está à vista."""
    id, icon, mode = "levels", "video-display", "levels"

    def title(self):
        return _("Screen and sound")

    def build(self):
        return self.launcher.build_levels()

    def set_focused(self, focused):
        _set_away(self.launcher.levels_view, not focused)

    def shown(self):
        self.launcher.show_levels_tab()

    def hidden(self):
        self.launcher.leave_levels()

    def move(self, direction):
        return self.launcher.move_in_levels(direction) or direction != "up"

    def perform(self, action):
        return self.launcher.levels_action(action)

    def hint(self, _mode):
        return self.launcher.levels_hint_text()


SCREENS: tuple = (WindowsScreen, LevelsScreen, QuickMenu, ProgramsScreen, UsageScreen)      # na ordem da barra; o Launcher abre no menu rápido, onde ele estiver
