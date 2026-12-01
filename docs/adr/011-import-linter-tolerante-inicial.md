# ADR 011 · Configuración inicial tolerante de `import-linter` (TP-01)

- **Estado:** Propuesto
- **Fecha:** 1 dic 2026
- **Decidido por:** Pendiente de aprobación (propuesto en B1)
- **Fuente:** `backend/.importlinter`; lineamientos técnicos, sección 5.1; [ADR 006](006-modulos-por-niveles.md).

## Contexto

El monolito modular exige que los módulos solo dependan de niveles inferiores y nunca importen partes internas de otros módulos ([ADR 006](006-modulos-por-niveles.md)). En B1 solo existen `core`, `acceso` y `auditoria` junto con esqueletos de módulos futuros, y existen casos puntuales legítimos o transitorios durante la construcción inicial.

## Decisión

Configurar `backend/.importlinter` con contratos por capas usando comodines (`sgda.modulos.*`) e `ignore_imports` explícitos con `unmatched_ignore_imports_alerting = none` (deuda técnica **TP-01**), documentando el compromiso de endurecerlo (quitar tolerancias no usadas y activar alertas) al finalizar la primera ronda de paquetes.

## Opciones descartadas

- **Exigir `unmatched_ignore_imports_alerting = error` desde el día 1:** rompería compilaciones intermedias mientras se crean y conectan los primeros módulos de P1–P11.
- **No activar `import-linter` hasta el final:** permitiría que se cuelen dependencias circulares o cruces de nivel difíciles de deshacer después.

## Consecuencias

- Bloquea desde el inicio los imports prohibidos graves (como usar `boto3` fuera de `archivos` o saltar niveles).
- Si se borra un import ignorado, `import-linter` no avisará hasta que se retire `unmatched_ignore_imports_alerting = none` al cerrar la primera ronda.
