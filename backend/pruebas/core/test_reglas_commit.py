"""Verifica que ningún módulo fuera de `core` llame `commit()` ni `rollback()`.

La transacción la maneja `core` con `@caso_de_uso` [LT 7.2]. De las dos opciones
que permite la guía (regla de `ruff` o prueba que busca el patrón), se eligió
**esta prueba**, por ser explícita y no depender de un plugin de lint.
"""

from __future__ import annotations

import re
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2] / "sgda"
PATRON = re.compile(r"\.(commit|rollback)\s*\(")


def test_ningun_modulo_fuera_de_core_llama_commit_o_rollback():
    ofensores = []
    for archivo in RAIZ.rglob("*.py"):
        partes = archivo.relative_to(RAIZ).parts
        if partes and partes[0] == "core":
            continue
        if PATRON.search(archivo.read_text(encoding="utf-8")):
            ofensores.append(str(archivo.relative_to(RAIZ)))
    assert not ofensores, "commit()/rollback() solo se permiten en core; aparecen en: " + ", ".join(
        ofensores
    )
