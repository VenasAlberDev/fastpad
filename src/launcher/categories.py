"""Regras puras das categorias do menu rápido: quais aparecem e os aplicativos de cada uma."""
from __future__ import annotations

from config.schema import LAUNCHERS_CATEGORY, normalize_categories
from i18n import _
from launcher.catalog import Category

EVERY = "*"             # "Todos": o menu rápido inteiro. Nunca é a de um aplicativo.
LAUNCHERS = LAUNCHERS_CATEGORY["id"]    # uma como as outras, que também mostra os sem categoria (`tab` vazio), se não foi apagada


def categories_of(config: dict) -> list:
    """A fileira: "Todos" e as do usuário, menos as ocultas. Com uma só, a fileira não aparece.

    Sem nenhuma criada, ou com todas ocultas, é "Todos": o menu rápido nunca fica sem os aplicativos. Ela também não se
    oculta se algum aplicativo não está em nenhuma das outras (sem categoria, e "Launchers" foi apagada)."""
    created = [Category(each["id"], each["name"], each["icon"] and f"{each['icon']}-symbolic")
               for each in normalize_categories((config or {}).get("launcher_tabs"))]
    row = [Category(EVERY, _("All"), "view-app-grid-symbolic"), *created]
    if not created:
        return row
    hidden = (config or {}).get("hidden_categories") or ()
    existing = {each.id for each in created}
    orphans = any((app.get("tab") or LAUNCHERS) not in existing for app in config.get("applications") or ())
    return [each for each in row if each.id not in hidden or each.id == EVERY and orphans] or row[:1]


def app_indices(apps, category_id) -> tuple:
    """Posições, na lista completa, dos aplicativos da categoria."""
    return tuple(index for index, app in enumerate(apps) if category_id == EVERY or (app.get("tab") or LAUNCHERS) == category_id)
