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


def _orden_lint_imports() -> list[str]:
    """Orden que **de verdad** corre el análisis de import-linter.

    `python -m importlinter.cli` NO sirve: el paquete no define `importlinter.__main__`,
    así que ese módulo se importa y el proceso sale con código 0 sin analizar nada (falso
    verde). Se usa, en orden: el script de consola `lint-imports` del PATH; el mismo script
    junto al intérprete actual (venv sin activar en PATH); y, como red de seguridad, el
    comando Click `lint_imports_command` invocado directamente (sí ejecuta el análisis y
    propaga el código de salida)."""
    ejecutable = shutil.which("lint-imports")
    if ejecutable:
        return [ejecutable]
    carpeta = Path(sys.executable).parent
    for nombre in ("lint-imports.exe", "lint-imports"):
        candidato = carpeta / nombre
        if candidato.exists():
            return [str(candidato)]
    return [
        sys.executable,
        "-c",
        "from importlinter.cli import lint_imports_command; lint_imports_command()",
    ]


def _ejecutar_lint_imports() -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        _orden_lint_imports(),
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
