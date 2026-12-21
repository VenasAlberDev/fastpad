#!/usr/bin/env python3
"""Tests for safe parsing of configured application commands."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from launcher.rules import build_launch_argv


def test_flatpak_command_is_split_into_executable_and_arguments():
    assert build_launch_argv("flatpak run net.pcsx2.PCSX2") == [
        "flatpak", "run", "net.pcsx2.PCSX2"
    ]


def test_configured_arguments_are_appended_as_tokens():
    assert build_launch_argv("flatpak run net.pcsx2.PCSX2", '--fullscreen -- "game.iso"') == [
        "flatpak", "run", "net.pcsx2.PCSX2", "--fullscreen", "--", "game.iso"
    ]


def test_quoted_executable_path_with_spaces_is_preserved():
    assert build_launch_argv('"/opt/Meu Aplicativo/bin/app"', '"arquivo com espaço.txt"') == [
        "/opt/Meu Aplicativo/bin/app", "arquivo com espaço.txt"
    ]


def test_empty_command_is_rejected():
    try:
        build_launch_argv("   ")
    except ValueError:
        return
    raise AssertionError("comando vazio deveria gerar ValueError")
