# Decisiones de arquitectura (ADR)

Toda decisión que cambie los lineamientos técnicos o que se tome entre varias opciones queda aquí como `NNN-titulo.md` con: **contexto, decisión, opciones descartadas y consecuencias** (lineamientos técnicos, sección 13.5).

Las primeras seis recogen las decisiones ya tomadas al iniciar el MVP (fuente: `docs/decisiones-tecnicas.md`).

| # | Título | Estado | Fecha |
|---|---|---|---|
| [001](001-stack-tecnologico.md) | Stack tecnológico y arquitectura general | Aceptada | 29 nov 2026 |
| [002](002-sesion-en-cookie-de-servidor.md) | Sesión en cookie de servidor (sin JWT) | Aceptada | 29 nov 2026 |
| [003](003-archivos-en-minio.md) | Archivos en MinIO, no como BLOB en MySQL | Aceptada | 29 nov 2026 |
| [004](004-cola-de-trabajos-en-mysql.md) | Cola de trabajos y eventos en MySQL con un proceso trabajador | Aceptada | 29 nov 2026 |
| [005](005-avisos-por-consulta-periodica.md) | Avisos por consulta periódica (polling) | Aceptada | 29 nov 2026 |
| [006](006-modulos-por-niveles.md) | Monolito modular con módulos por niveles | Aceptada | 29 nov 2026 |
| [007](007-almacenamiento-objetos.md) | Almacenamiento de objetos tras el fin de MinIO CE | Aceptada | 30 nov 2026 |
| [008](008-usuario-de-vigilancia.md) | Usuario de vigilancia de transacciones en MySQL (D3) | Aceptada | 1 dic 2026 |
| [009](009-uv-y-uv-lock.md) | Gestión de dependencias Python con `uv` y `uv.lock` (D6) | Aceptada | 1 dic 2026 |
| [010](010-ci-github-actions-y-dependabot.md) | Integración continua con GitHub Actions y Dependabot (D5) | Aceptada | 1 dic 2026 |
| [011](011-import-linter-tolerante-inicial.md) | Configuración inicial tolerante de `import-linter` (TP-01) | Aceptada | 1 dic 2026 |
| [012](012-creado-por-y-usuario-sistema.md) | `creado_por` y usuario de sistema `id = 1` | Aceptada | 1 dic 2026 |
| [013](013-auth-me-debe-cambiar-contrasena.md) | Inclusión de `debe_cambiar_contrasena` en `GET /api/v1/auth/me` | Aceptada | 1 dic 2026 |
| [014](014-almacen-detras-de-un-protocolo.md) | El almacén de objetos detrás de un protocolo (`archivos.almacenamiento`) | Aceptada | 5 dic 2026 |
| [015](015-reportes-nivel-8.md) | `reportes` sube al nivel 8, encima de `liquidacion` (D1 de P11) | Propuesta | 8 dic 2026 |

## Cómo agregar un ADR

1. Numera con el siguiente consecutivo (`007-…`).
2. Usa las secciones Contexto, Decisión, Opciones descartadas y Consecuencias.
3. Enlaza los ADR relacionados y actualiza esta tabla.
4. Un ADR no se edita para cambiar una decisión pasada: se crea uno nuevo que la reemplace y se marca el anterior como «Reemplazada por NNN».
