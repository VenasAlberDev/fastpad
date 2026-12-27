"""Módulos: o que só serve a um aparelho ou programa, cada um na sua pasta.

O resto do FastPad só importa a porta de cada um, `modules.<nome>`; o módulo só importa a si mesmo e `paths`. Os dados
ficam em `paths.module_dir(<nome>)`. Os de TV cumprem `tv_contract.py`, que também importam, e só `tvs.py` os conhece pelo nome.
"""
