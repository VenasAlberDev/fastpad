"""Conferência da navegação por posição, independente da implementação: só olha retângulos."""
from input.spatial import OPPOSITE, Rect  # noqa: F401  (Rect é usado por quem importa)


def scattered(random, count, width=900, height=700):
    """Retângulos sorteados, sem sobreposição."""
    rects = {}
    for _ in range(count * 40):
        if len(rects) == count:
            break
        size = random.choice((40, 80, 120, 300)), random.choice((24, 36, 60, 110))
        new = Rect(random.randrange(width - size[0]), random.randrange(height - size[1]), *size)
        if all(new.x + new.width + 4 <= r.x or r.x + r.width + 4 <= new.x
               or new.y + new.height + 4 <= r.y or r.y + r.height + 4 <= new.y for r in rects.values()):
            rects[f"i{len(rects)}"] = new
    return rects


def in_rows(random, rows):
    """Linhas de tamanhos sorteados, como as de uma tela comum."""
    rects, y = {}, 0
    for row in range(rows):
        height, x = random.choice((30, 50, 90)), random.randrange(0, 200)
        for column in range(random.randint(1, 5)):
            width = random.choice((50, 90, 160, 400))
            rects[f"{row}.{column}"] = Rect(x, y, width, height)
            x += width + random.choice((4, 20, 120))
        y += height + random.choice((4, 20))
    return rects


def beside(a, b):
    """Dividem na vertical ao menos metade da altura do menor."""
    return (min(a.y + a.height, b.y + b.height) - max(a.y, b.y)) * 2 >= min(a.height, b.height)


def complaint(rects, here, direction, target):
    """O que há de errado em ir de `here` a `target` (ou em ficar, se None); None se está certo."""
    a = rects[here]
    across, sign = direction in ("left", "right"), -1 if direction in ("left", "up") else 1

    def ahead(b):
        if across:
            return beside(a, b) and (b.center_x - a.center_x) * sign > 0
        return not beside(a, b) and (b.center_y - a.center_y) * sign > 0
    options = {key: rect for key, rect in rects.items() if key != here and ahead(rect)}
    if target is None:
        return f"parou, mas havia {sorted(options)}" if options else None
    if target not in options:
        return f"{target} não fica nesse sentido"
    b = rects[target]
    for key, rect in options.items():
        if key == target:
            continue
        if across and abs(rect.center_x - a.center_x) < abs(b.center_x - a.center_x):
            return f"pulou {key}, mais perto que {target}"
        if not across:
            first, last = (a, b) if sign > 0 else (b, a)
            if rect.y >= first.y + first.height and rect.y + rect.height <= last.y:
                return f"pulou {key}, entre os dois"
    return None


def reachable(start, step):
    """Tudo a que se chega a partir de `start`; `step(item, direção)` devolve o vizinho ou None."""
    seen, queue = {start}, [start]
    while queue:
        item = queue.pop()
        for direction in OPPOSITE:
            target = step(item, direction)
            if target is not None and target not in seen:
                seen.add(target)
                queue.append(target)
    return seen
