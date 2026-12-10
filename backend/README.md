# Backend SGDA

Monolito modular en FastAPI + SQLAlchemy 2 (síncrono) + MySQL 8, con un proceso
trabajador aparte. Paquete **B1 · Base del backend**
(`docs/guias/paquetes/b1-base-backend.md`).

Esta guía deja listo lo que P1–P11 necesitan para escribir su módulo **sin leer el
código de core**. Es un índice: el detalle vive en los lineamientos
(`docs/guias/lineamientos-tecnicos.md`, citados como **LT §n**), las decisiones de
arquitectura en `docs/adr/` (p. ej. ADR 002 sesión, ADR 004 cola/trabajador, ADR 006 módulos)
y el contrato público de core en la guía de B1, sección 6.

Los **ejemplos canónicos que compilan** son las pruebas reales (corren en CI):
`pruebas/modulos/acceso/test_sesion_permisos.py`, `pruebas/core/test_eventos.py`,
`pruebas/core/test_trabajos.py`, `pruebas/core/test_idempotencia.py`,
`pruebas/core/test_configuracion.py`. Copia de ahí; si una firma cambia, la prueba
falla y este README se corrige en el mismo PR.

## Requisitos y puesta en marcha

- Python 3.12+ y [`uv`](https://docs.astral.sh/uv/) para dependencias y entorno.
- El entorno completo (Nginx, backend, trabajador, MySQL, MinIO) se levanta con Docker
  Compose desde `infra/` (tarea T2).

```bash
cd backend
uv sync                        # crea el entorno e instala según uv.lock
uv run ruff check . ; uv run ruff format --check .
uv run lint-imports            # contratos de acoplamiento (.importlinter)
uv run pytest                  # pruebas (integración: requieren MySQL en Docker)
```

**Base de pruebas limpia (V-P5-3).** Las pruebas de integración usan `SGDA_TEST_BD_URL` y
recrean el esquema al empezar. No corras dos suites a la vez contra la misma base: MySQL
responde `1684 … concurrent DDL statement` y el arranque de la prueba falla (no es un fallo
del código). Para repetir una corrida, espera a que termine la anterior o usa otra base.

Arranque: la web es una **fábrica**, `gunicorn sgda.main:crear_app()`; el trabajador,
`python -m sgda.trabajador`; las semillas, `python -m sgda.semillas [--grupo core|acceso|todo]`.

## 1. Una ruta feliz, de punta a punta

```python
# modulos/<modulo>/api.py — traduce HTTP ↔ servicio, sin lógica de negocio
from typing import Annotated
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sgda.core.db import sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import UsuarioActual, usuario_actual
from . import servicio
from .esquemas import PeticionNueva

router = APIRouter(prefix="/peticiones-extra", tags=["peticiones"])


@router.post("", status_code=201)
@con_idempotencia  # misma Idempotency-Key → misma respuesta
def registrar(
    datos: PeticionNueva,
    usuario: Annotated[UsuarioActual, Depends(usuario_actual)],
    db: Annotated[Session, Depends(sesion_bd)],
) -> dict:
    return servicio.registrar(db, usuario, datos)
```

```python
# modulos/<modulo>/servicio.py — una transacción por caso de uso [LT §7.2]
from sgda.core.db import caso_de_uso
from sgda.core.seguridad import exigir_permiso
from sgda.core import eventos
from sgda.modulos.auditoria import servicio as auditoria  # solo el servicio público


@caso_de_uso
def registrar(db, usuario, datos):
    exigir_permiso(usuario, "peticiones.registrar")  # permiso, nunca el nombre del rol
    fila = ...  # db.add(...); db.flush()
    auditoria.registrar(
        db,
        usuario,
        "crear",
        tabla="peticion_extra",
        registro_id=fila.id,
        despues={"paciente_id": fila.paciente_id},
    )
    eventos.publicar(db, eventos.Evento.PETICION_REGISTRADA, {"peticion_extra_id": fila.id})
    return {"id": fila.id}
```

## 2. Piezas de core (contrato: guía B1 §6)

- Transacción `@caso_de_uso` (abre/confirma, reintenta un deadlock). Sesión: `usuario_actual`;
  permisos: `exigir_permiso(usuario, codigo)` [LT §11.3].
- Idempotencia de POST de acción: `@con_idempotencia` [LT §7.4]. Errores de dominio:
  `DatosInvalidos`, `SinPermiso`, `NoEncontrado`, `Conflicto(mensaje, codigo)` [LT §12].
- Listas: `core.paginacion` (`FiltrosBase`, `RangoFechas`, `paginar`). Bloqueos de estado:
  `core.concurrencia.bloquear` [LT §7.4].
- Eventos: `eventos.publicar(db, Evento.X, {...})` y `@eventos.al("x")` [LT §6].
- Trabajos: `trabajos.encolar/manejador(..., al_fallar=...)/avanzar/guardar_punto_control/respuesta_aceptada` [LT §8]. El callback opcional `al_fallar` se ejecuta solo cuando un trabajo agota reintentos y pasa a `fallido` (p. ej. `cargas` revierte `validando` → `rechazada` y `aplicando` → `lista` con registro en `bitacora`).
- Tareas del trabajador: `@tareas.programada("nombre")` [LT §7.5]. Parámetros:
  `configuracion.valor(db, clave)` (única fuente, sin caché) [LT §13.6].
- Fechas/zonas: `tiempo.ahora_utc/fecha_local/a_local/a_iso_utc` (`a_iso_utc` serializa instantes UTC con sufijo `Z`). Excel/CSV seguros:
  `exportacion.escribir_texto/valor_csv/libro_desde_filas` [LT §11.4].
- Bitácora: `auditoria.servicio.registrar(db, usuario, accion, tabla, registro_id, antes, despues)`.

### Piezas de B2 (archivos y cargas; guía B2 §6)

- Archivos: `archivos.servicio.guardar_archivo/abrir_archivo/registrar_verificador_acceso`. El
  almacén es un protocolo (`archivos.almacenamiento`, [ADR 014](../docs/adr/014-almacen-detras-de-un-protocolo.md));
  `archivos.manejadores` registra el adaptador S3.
- Lectores: cada fuente implementa `cargas.dominio.Lector` (`tipo`, `subtipos`, `campos_requeridos`,
  `permiso_cargar`, `validar_campos`, `leer`, `validar`, `aplicar`, `resumen`) y lo registra con
  `cargas.servicio.registrar_lector`. Para guardar equivalencias de dietas (D2) implementa además
  `al_corregir_observacion` (`LectorConCorreccion`). `aplicar` recibe `FilaParaAplicar` con
  `correcciones` (`{campo: valor}`) y `ContextoCarga.campos` (`mes`, `modo`…).
- Ganchos: `registrar_verificador_periodo` (`parametros`), `registrar_verificador_corte`
  (`programacion`), `registrar_resolutor(clase, fn)` (mostrar el nombre de un periodo, franja o sección sin leer sus tablas).
- Para `programacion` y `cierre`: `cargas.servicio.marcar_publicadas(db, usuario, carga_ids)`,
  `hay_cargas_aplicando(db, periodo_id=None)`, `listar_filas_validas(db, carga_id, despues_de_id, limite)`.
- Un archivo `trabajos.py` de un módulo no se importa solo: el módulo lo importa desde su
  `manejadores.py` (el trabajador y la web solo cargan `manejadores`, `lector`, `resumen`, `tareas`).

## 3. Prohibido (rompe la build o la revisión)

- `commit()`/`rollback()` fuera de core: la transacción la maneja `@caso_de_uso`.
- Importar las **tripas** de otro módulo: solo su `servicio` público (`import-linter`).
- Efectos **externos** (correo, S3, otro sistema) dentro de `@caso_de_uso`: se reintenta por
  deadlock. Para eso se **publica un evento**; el trabajador lo entrega una sola vez.
- **Datos personales** en logs, eventos, errores o `trabajo.resultado`/`ultimo_error`
  (nombre, documento, historia clínica) [LT §11.5–11.6].
- `DELETE` en datos del negocio (vigencias, cuentas desactivadas, correcciones) [LT §9.1].

## 4. Lo que se olvida fácil (con el porqué)

- **`Idempotency-Key` en todo POST de acción** (si falta, 400): evita doble ejecución al reintentar.
- **`version` en PATCH** (si es vieja, 409 `cambio_concurrente`): concurrencia optimista [D2].
- **`FOR UPDATE` en orden periodo → versión → envío → registros**: mismo orden siempre, para no
  cruzar bloqueos [LT §7.4].
- **Manejadores de eventos idempotentes**: un evento puede llegar dos veces; no puede duplicar efecto [LT §6].
- **`Annotated[Filtros, Query()]`** en las listas: sin eso, `extra="forbid"` no aplica a los
  parámetros de consulta y un filtro inválido no da 400.
- **Contratos y reglas de B2 (`archivos` / `cargas`)**: `cargas.consultar_todas` da lectura global (Hotelería); `cargas.servicio.registrar_resolutor` resuelve nombres de `periodo`, `franja` y `seccion`; el índice `ix_carga_cargada_en_id` cubre el listado general por `(cargada_en, id)`; y al aceptar observaciones de `TIPOS_SOLO_ACEPTAR` (sin corrección), `fila_carga.estado` pasa a `'descartada'` (no cuenta en `filas_validas`).

## 5. Cómo probar

- Contra **MySQL 8 en Docker**, nunca SQLite [LT §13.2]. Fixtures de `pruebas/conftest.py`:
  `fabrica_sesion_pruebas` (sesión), `esquema_creable` (70 tablas, limpio por prueba) y `sesion_de(cliente, usuario)` (crea sesión directa en BD, coloca cookies y devuelve el token CSRF). La sesión
  propia de core (idempotencia, eventos, trabajos, resolutor) se apunta a la de pruebas con
  `monkeypatch.setattr("sgda.core.<mod>.FabricaSesion", fabrica_sesion_pruebas)`.
- **Reloj simulado**: pasa `ahora=` a las funciones que lo aceptan (`eventos`, `trabajos`, `tareas`);
  nunca `NOW()` de MySQL. Fuente única: `tiempo.ahora_utc`.
- **Dos peticiones a la vez (concurrencia)** [T22]: usa `dos_peticiones_a_la_vez` o
  `ejecutar_en_paralelo` de `pruebas/concurrencia/ayudas.py` con `@pytest.mark.concurrencia`
  (cada hilo con su propia sesión/`TestClient` y `barrera.wait()` justo antes de la operación
  crítica; verifica el estado final en la BD, no solo el código HTTP).
- **Semillas mínimas**: `python -m sgda.semillas --grupo acceso`, o en una prueba `sgda.semillas.aplicar`.
- Supuestos con su número en el nombre: `test_s27_...`.

```bash
# Windows (PowerShell) o Linux (bash): mismos comandos de uv/pytest
# PowerShell:  $env:SGDA_TEST_BD_URL = "mysql+pymysql://root:...@127.0.0.1:3309/sgda_test"
# bash:        export SGDA_TEST_BD_URL="mysql+pymysql://root:...@127.0.0.1:3309/sgda_test"
uv run pytest -q                                   # toda la suite
uv run pytest pruebas/core/test_eventos.py -q      # un archivo
uv run pytest -q -k idempotencia                   # un caso
```

> `uv`, `gh` y `pre-commit` deben estar en el `PATH` (en Windows, `%USERPROFILE%\.local\bin`).

## 6. Migraciones [LT §9.2]

- El dueño de las tablas escribe su migración; **B** la revisa. Nombre con el módulo
  (`YYYYMMDD_HHMM_<modulo>_<cambio>.py`). **Trae `main` antes** y mantén **una sola cabeza**
  (`alembic heads`). Revisa a mano las `CHECK`/columnas generadas (`alembic check` no las cubre).
- Los permisos por tabla de `sgda_app` (solo `SELECT, INSERT` en `bitacora`; `DELETE` solo en las
  tablas técnicas) se aplican en un **script aparte** después de migrar
  (`infra/mysql/post-migracion-permisos.sql`), no dentro de una migración.

## 7. Estructura y cómo pedir algo de B1

```
sgda/
├── core/        # nivel 0: config, BD, seguridad, errores, eventos, trabajos, tareas, salud, ...
├── modulos/     # un paquete por módulo (niveles 1..7); las capas se crean al usarlas [LT §5.1-5.2]
├── main.py      # fábrica crear_app()        sgda/semillas/   # python -m sgda.semillas
└── trabajador.py# proceso trabajador
```

No parchees `core` por tu cuenta: abre un **PR o issue** con la pieza que necesitas (firma y para
qué). Cambiar una firma pública de la sección 6 es un cambio de contrato: se avisa en el canal del
equipo y se anota aquí [PLAN «Reglas», regla 3].
