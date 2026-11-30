# Backend SGDA

Monolito modular en FastAPI + SQLAlchemy 2 (síncrono) + MySQL 8, con un proceso
trabajador aparte. Paquete **B1 · Base del backend**
(`docs/guias/paquetes/b1-base-backend.md`).

> Guía de uso para los demás paquetes (cómo escribir un caso de uso, publicar un
> evento, encolar un trabajo, etc.): pendiente en la tarea **T19**.

## Requisitos

- Python 3.12+
- [`uv`](https://docs.astral.sh/uv/) para dependencias y entorno.

## Puesta en marcha (desarrollo)

```bash
cd backend
uv sync                 # crea el entorno e instala según uv.lock
uv run ruff check .     # lint
uv run ruff format --check .
uv run lint-imports     # contratos de acoplamiento (.importlinter)
uv run pytest           # pruebas (requieren MySQL en Docker para integración)
```

El entorno completo (Nginx, backend, trabajador, MySQL y MinIO) se levanta con
Docker Compose desde `infra/` (tarea **T2**).

## Estructura

```
sgda/
├── core/        # nivel 0: config, BD, seguridad, errores, eventos, trabajos, ...
└── modulos/     # un paquete por módulo (niveles 1..7); ver LT 5.1
```

Las capas de cada módulo (`api`, `servicio`, `repositorio`, `modelos`,
`esquemas`, `dominio`, …) se crean solo cuando se usan [LT 5.2]. Las reglas de
import las verifica `lint-imports` con `.importlinter` [LT 5.3].
