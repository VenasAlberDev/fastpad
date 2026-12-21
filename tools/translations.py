#!/usr/bin/env python3
"""Traduções: os textos de interface do código (em inglês, dentro de `_()`) e os arquivos `po/<idioma>.po`.

Uso: python3 tools/translations.py update            põe em po/*.po as mensagens novas do código (sem tradução) e
                                                     tira as que o código não usa mais; mostra o que falta traduzir
     python3 tools/translations.py check             código 1 se alguma mensagem do código não tem tradução
     python3 tools/translations.py compile DESTINO   gera DESTINO/<idioma>/LC_MESSAGES/fastpad.mo

Sem dependência nova: o `.mo` é gerado aqui mesmo (o `msgfmt` do gettext pode não estar instalado). O build do `.deb`,
a instalação manual e os testes chamam `compile`. Sem `.mo` o programa abre em inglês (`src/i18n.py`).
"""
from __future__ import annotations

import argparse
import ast
import re
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
PO_DIR = ROOT / "po"
DOMAIN = "fastpad"
HEADERS = {
    "pt_BR": ("Project-Id-Version: fastpad\n"
              "Language: pt_BR\n"
              "MIME-Version: 1.0\n"
              "Content-Type: text/plain; charset=UTF-8\n"
              "Content-Transfer-Encoding: 8bit\n"
              "Plural-Forms: nplurals=2; plural=(n > 1);\n"),
}
PLACEHOLDER = re.compile(r"\{[^{}]*\}|%[sdr]")


# --- mensagens do código ------------------------------------------------------------------------------------------
@dataclass
class Message:
    msgid: str
    places: list[str] = field(default_factory=list)      # os arquivos que a usam (sem a linha: o .po não muda
                                                          # a cada linha acrescentada acima de um texto)


class SourceError(Exception):
    pass


def translated_calls(tree: ast.AST):
    """Cada chamada `_(...)` do código."""
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "_":
            yield node


def source_messages(src: Path = SRC) -> dict[str, Message]:
    """As mensagens de `_()` em src/, na ordem em que aparecem. O argumento tem de ser um texto literal só: com
    variável ou f-string, a mensagem não chegaria ao arquivo de tradução."""
    messages: dict[str, Message] = {}
    problems = []
    for path in sorted(src.rglob("*.py")):
        rel = path.relative_to(src.parent).as_posix()
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for call in sorted(translated_calls(tree), key=lambda node: (node.lineno, node.col_offset)):
            if (len(call.args) != 1 or call.keywords or not isinstance(call.args[0], ast.Constant)
                    or not isinstance(call.args[0].value, str) or not call.args[0].value):
                problems.append(f"{rel}:{call.lineno}: _() precisa de um texto literal, sem variável nem f-string")
                continue
            text = call.args[0].value
            places = messages.setdefault(text, Message(text)).places
            if rel not in places:
                places.append(rel)
    if problems:
        raise SourceError("\n".join(problems))
    return messages


# --- arquivo .po --------------------------------------------------------------------------------------------------
def _unquote(line: str) -> str:
    return ast.literal_eval(line)       # as mesmas sequências de escape de um texto Python entre aspas duplas


def read_po(path: Path) -> dict[str, str]:
    """{msgid: msgstr} do arquivo, inclusive o cabeçalho (msgid ""). Só o que este projeto escreve: sem msgctxt
    nem plural."""
    entries: dict[str, str] = {}
    msgid = msgstr = None
    target = None

    def flush():
        if msgid is not None:
            entries[msgid] = msgstr or ""

    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("msgid "):
            flush()
            msgid, msgstr, target = _unquote(line[6:]), None, "id"
        elif line.startswith("msgstr "):
            msgstr, target = _unquote(line[7:]), "str"
        elif line.startswith('"') and target == "id":
            msgid += _unquote(line)
        elif line.startswith('"') and target == "str":
            msgstr += _unquote(line)
        else:
            raise ValueError(f"{path}:{number}: linha não reconhecida: {raw!r}")
    flush()
    return entries


def _quote(text: str) -> str:
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("\t", "\\t").replace("\n", "\\n") + '"'


def _field(keyword: str, text: str) -> list[str]:
    if "\n" not in text.rstrip("\n"):
        return [f"{keyword} {_quote(text)}"]
    parts = text.splitlines(keepends=True)
    return [f'{keyword} ""'] + [_quote(part) for part in parts]


def write_po(path: Path, language: str, messages: dict[str, Message], translations: dict[str, str]) -> None:
    lines = [f"# Tradução do FastPad: {language}.",
             "# Gerado e atualizado por tools/translations.py update; só o msgstr se edita à mão.",
             *_field("msgid", ""), *_field("msgstr", HEADERS[language]), ""]
    for message in messages.values():
        lines.append("#: " + " ".join(message.places))
        if PLACEHOLDER.search(message.msgid) and "{" in message.msgid:
            lines.append("#, python-brace-format")
        lines += _field("msgid", message.msgid)
        lines += _field("msgstr", translations.get(message.msgid, ""))
        lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def languages(po_dir: Path = PO_DIR) -> list[str]:
    return sorted(path.stem for path in po_dir.glob("*.po"))


def problems(messages: dict[str, Message], translations: dict[str, str]) -> list[str]:
    """O que impede a tradução de estar completa: mensagem sem tradução, tradução que o código não usa mais e
    marcadores ({nome}, %s) diferentes entre o original e a tradução."""
    found = []
    for msgid in messages:
        if not translations.get(msgid):
            found.append(f"sem tradução: {msgid!r}")
        elif sorted(PLACEHOLDER.findall(msgid)) != sorted(PLACEHOLDER.findall(translations[msgid])):
            found.append(f"marcadores diferentes: {msgid!r} -> {translations[msgid]!r}")
    found += [f"não usada pelo código: {msgid!r}" for msgid in translations if msgid and msgid not in messages]
    return found


# --- arquivo .mo --------------------------------------------------------------------------------------------------
def mo_bytes(entries: dict[str, str]) -> bytes:
    """O formato binário do GNU gettext (o mesmo do msgfmt), só com as mensagens traduzidas."""
    items = sorted((key.encode("utf-8"), value.encode("utf-8")) for key, value in entries.items()
                   if value or key == "")
    count = len(items)
    header_size = 7 * 4
    ids_offset = header_size
    strs_offset = ids_offset + count * 8
    data_offset = strs_offset + count * 8
    ids_table, strs_table, data = [], [], b""
    for key, _value in items:
        ids_table.append((len(key), data_offset + len(data)))
        data += key + b"\0"
    for _key, value in items:
        strs_table.append((len(value), data_offset + len(data)))
        data += value + b"\0"
    output = struct.pack("<7I", 0x950412DE, 0, count, ids_offset, strs_offset, 0, 0)
    output += b"".join(struct.pack("<2I", *pair) for pair in ids_table)
    output += b"".join(struct.pack("<2I", *pair) for pair in strs_table)
    return output + data


def compile_all(destination: Path, po_dir: Path = PO_DIR) -> list[Path]:
    written = []
    for language in languages(po_dir):
        target = destination / language / "LC_MESSAGES" / f"{DOMAIN}.mo"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(mo_bytes(read_po(po_dir / f"{language}.po")))
        written.append(target)
    return written


# --- linha de comando ---------------------------------------------------------------------------------------------
def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("update", help="acrescenta e tira mensagens de po/*.po conforme o código")
    commands.add_parser("check", help="código 1 se falta alguma tradução")
    compile_parser = commands.add_parser("compile", help="gera os .mo")
    compile_parser.add_argument("destination", type=Path)
    args = parser.parse_args(argv)

    if args.command == "compile":
        for path in compile_all(args.destination):
            print(path)
        return 0
    try:
        messages = source_messages()
    except SourceError as exc:
        print(exc, file=sys.stderr)
        return 1
    status = 0
    for language in languages():
        path = PO_DIR / f"{language}.po"
        translations = read_po(path)
        if args.command == "update":
            write_po(path, language, messages, translations)
            translations = read_po(path)
        found = problems(messages, translations)
        for problem in found:
            print(f"{path.relative_to(ROOT)}: {problem}", file=sys.stderr)
        status = status or int(bool(found))
        print(f"{language}: {len(messages)} mensagens, {len(found)} pendências")
    return status


if __name__ == "__main__":
    raise SystemExit(main())
