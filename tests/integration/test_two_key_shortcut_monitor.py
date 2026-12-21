"""0.12.0: o laço REAL do monitor (`watch_global_key`) com um atalho de duas teclas comuns (F1+F2)."""
import unittest

import pytest

import test_keyboard_combo_monitor as base

pytestmark = pytest.mark.slow   # laço real do monitor, com esperas

F1, F2, F3 = 59, 60, 61
COMBO = {"launcher_hotkey_code": F2, "launcher_hotkey_name": "F2",
         "launcher_hotkey_combo": [F1, F2]}


class MonitorDuasTeclas(unittest.TestCase):
    run_events = base.MonitorLoop.run_events      # reaproveita o teclado falso e o laço real

    def test_as_duas_juntas_abrem_o_launcher(self):
        opened = self.run_events(COMBO, [(F1, 1), (F2, 1), (F2, 0), (F1, 0)])
        self.assertEqual(len(opened), 1)

    def test_na_ordem_inversa_tambem(self):
        self.assertEqual(len(self.run_events(COMBO, [(F2, 1), (F1, 1), (F1, 0), (F2, 0)])), 1)

    def test_uma_so_nao_abre(self):
        self.assertEqual(self.run_events(COMBO, [(F1, 1), (F1, 0)]), [])
        self.assertEqual(self.run_events(COMBO, [(F2, 1), (F2, 0)]), [])

    def test_com_outra_tecla_no_meio_nao_abre(self):
        self.assertEqual(self.run_events(COMBO, [(F1, 1), (F3, 1), (F3, 0), (F1, 0)]), [])

    def test_soltar_uma_e_apertar_de_novo_com_a_outra_segurada_nao_repete(self):
        opened = self.run_events(COMBO, [(F1, 1), (F2, 1), (F2, 0), (F2, 1), (F2, 0), (F1, 0)])
        self.assertEqual(len(opened), 1, "o debounce de 0,8 s e a regra 'completa o conjunto' evitam repetir")
