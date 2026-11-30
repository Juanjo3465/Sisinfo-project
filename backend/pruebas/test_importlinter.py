"""Demuestra que los contratos de `.importlinter` se aplican de verdad [LT 5.3].

La prueba crea un import prohibido en un archivo temporal dentro de `sgda.core`
(nivel 0, que no puede importar ningún módulo) y comprueba que `lint-imports`
falla. Luego borra el archivo. Así se verifica el mecanismo sin depender de que
las capas internas de los módulos ya existan.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

RAIZ_BACKEND = Path(__file__).resolve().parent.parent


def _ejecutar_lint_imports() -> subprocess.CompletedProcess[str]:
    ejecutable = shutil.which("lint-imports")
    orden = [ejecutable] if ejecutable else [sys.executable, "-m", "importlinter.cli"]
    return subprocess.run(
        orden,
        cwd=RAIZ_BACKEND,
        capture_output=True,
        text=True,
        check=False,
    )


def test_lint_imports_pasa_sin_violaciones() -> None:
    """Con el código actual, todos los contratos están en verde."""
    resultado = _ejecutar_lint_imports()
    assert resultado.returncode == 0, (
        "lint-imports debería pasar sin violaciones.\n"
        f"salida:\n{resultado.stdout}\n{resultado.stderr}"
    )


def test_lint_imports_detecta_un_import_prohibido() -> None:
    """Un import que rompe el contrato de niveles hace fallar lint-imports."""
    archivo = RAIZ_BACKEND / "sgda" / "core" / "_prueba_prohibida.py"
    archivo.write_text(
        "# Archivo temporal de prueba: core (nivel 0) no puede importar un módulo.\n"
        "from sgda.modulos import reportes as _reportes  # noqa: F401\n",
        encoding="utf-8",
    )
    try:
        resultado = _ejecutar_lint_imports()
    finally:
        archivo.unlink(missing_ok=True)

    assert resultado.returncode != 0, (
        "lint-imports debería fallar ante un import prohibido.\n"
        f"salida:\n{resultado.stdout}\n{resultado.stderr}"
    )
    assert "niveles" in resultado.stdout.lower() or "broken" in resultado.stdout.lower()
