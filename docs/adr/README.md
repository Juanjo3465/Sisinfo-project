# Decisiones de arquitectura (ADR)

Toda decisión que cambie los lineamientos técnicos o que se tome entre varias opciones queda aquí como `NNN-titulo.md` con: **contexto, decisión, opciones descartadas y consecuencias** (lineamientos técnicos, sección 13.5).

Las primeras seis recogen las decisiones ya tomadas al iniciar el MVP (fuente: `docs/decisiones-tecnicas.md`).

| # | Título | Estado |
|---|---|---|
| [001](001-stack-tecnologico.md) | Stack tecnológico y arquitectura general | Aceptada |
| [002](002-sesion-en-cookie-de-servidor.md) | Sesión en cookie de servidor (sin JWT) | Aceptada |
| [003](003-archivos-en-minio.md) | Archivos en MinIO, no como BLOB en MySQL | Aceptada |
| [004](004-cola-de-trabajos-en-mysql.md) | Cola de trabajos y eventos en MySQL con un proceso trabajador | Aceptada |
| [005](005-avisos-por-consulta-periodica.md) | Avisos por consulta periódica (polling) | Aceptada |
| [006](006-modulos-por-niveles.md) | Monolito modular con módulos por niveles | Aceptada |

## Cómo agregar un ADR

1. Numera con el siguiente consecutivo (`007-…`).
2. Usa las secciones Contexto, Decisión, Opciones descartadas y Consecuencias.
3. Enlaza los ADR relacionados y actualiza esta tabla.
4. Un ADR no se edita para cambiar una decisión pasada: se crea uno nuevo que la reemplace y se marca el anterior como «Reemplazada por NNN».
