---
name: documentacion
description: Documentación ágil del MVP del SGDA (gestor de dietas del Hospital Militar Central). Úsalo cuando haya que crear o actualizar documentación técnica del proyecto —al cerrar una tarea o sprint, documentar un endpoint o una decisión, o cuando el usuario pida "documentar" algo del SGDA. Documenta DENTRO de la estructura canónica de docs/ (sin duplicar) y lleva el registro por sprint. Impone Markdown en docs/, datos solo sintéticos (Ley 1581 de 2012) y estados Implementado/Aprobado/Pendiente.
---

# Skill: documentación ágil del gestor de dietas

## Propósito

Documentar de forma rápida, clara y suficiente el MVP del SGDA sin convertirse en
un proyecto paralelo. La IA documenta lo que encuentra en el código y en las
pruebas; no presenta suposiciones como decisiones aprobadas. Si falta información,
la marca como `Pendiente` y sigue con el alcance verificable.

**Regla de oro contra la duplicidad:** cada tema tiene **un solo documento dueño**
(ver el mapa de abajo). Documentar es **actualizar el documento dueño**, no crear
uno nuevo en paralelo. El único artefacto que este skill crea de cero es el
registro por sprint.

## Reglas no negociables

1. Toda documentación técnica es Markdown (`.md`) dentro de `docs/`.
2. Se actualiza sprint a sprint según el ciclo de ISO/IEC 29110: planificar,
   ejecutar, revisar y cerrar.
3. La API se documenta en su documento dueño (`docs/api/mapa-api.md`) y, cuando
   exista, en el OpenAPI que genera FastAPI. No se crea un segundo documento de API.
4. Prohibido usar, sugerir, reconstruir o inventar datos reales de pacientes
   (Ley 1581 de 2012). Ejemplos, pruebas y cargas útiles solo con datos sintéticos.
5. Nada de secretos, credenciales, tokens, datos de producción ni información que
   identifique a una persona. Si aparece un dato potencialmente real, detener su
   incorporación y pedir que se reemplace por un valor sintético.

## Mapa de documentación: un dueño por tema

Antes de escribir, ubicar el tema en este mapa y **editar su documento dueño**.

| Tema | Documento dueño | Al documentar |
|---|---|---|
| Qué es el sistema, para quién, qué hace | `docs/contexto-sgda.md` | Ajustar si cambia el alcance general |
| Arquitectura (capas, flujos, despliegue) | `docs/guias/lineamientos-tecnicos.md` (§1 y afines) | Actualizar la sección; **no** crear `arquitectura.md` |
| Decisiones de arquitectura | `docs/adr/NNN-titulo.md` | Nuevo ADR por decisión (contexto, decisión, opciones descartadas, consecuencias) |
| Decisiones acordadas con equipo/cliente | `docs/decisiones-tecnicas.md` | Añadir/actualizar la decisión |
| Contrato de la API | `docs/api/mapa-api.md` (+ OpenAPI de FastAPI) | Actualizar ruta/método/códigos; **no** crear `api.md` |
| Tablas y reglas de negocio | `docs/modelo/modelo-datos.md` | Actualizar la tabla/regla afectada |
| Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | Registrar o actualizar `S-nn` en el mismo PR |
| Cómo se implementa un paquete | `docs/guias/paquetes/<paquete>.md` | Actualizar la guía del paquete |
| Pantallas y prototipo | `docs/prototipo/` | Fichas y convenciones |
| **Avance por sprint** | `docs/sprints/sprint-<numero>.md` | **Lo crea y mantiene este skill** (ver abajo) |
| Índice humano | `docs/README.md` | Enlaces a los dueños anteriores (sin repetir su contenido) |

Reglas de no-duplicación:

- Si un tema ya tiene dueño, **no** se crea otro documento: se edita el dueño.
- Nunca se copia el código ni se repite el contenido de otro documento; se **enlaza**.
- Estados de cada afirmación/decisión: `Implementado` (existe en código o pruebas),
  `Aprobado` (decisión o requisito validado), `Pendiente` (falta implementación o validación).

## Lo único que crea este skill

### `docs/sprints/sprint-<numero>.md`

Registro corto por sprint:

- objetivo del sprint;
- qué se documentó y en qué documento dueño (enlaces);
- cambios técnicos relevantes;
- pruebas ejecutadas o pendientes;
- requisitos tocados (`RF-###`, `RNF-###`) para la trazabilidad, sin copiar su definición;
- riesgos, decisiones y deuda documental;
- siguiente acción recomendada.

Si no hubo cambios en una categoría, escribir `Sin cambios`. No es un informe extenso.

### `docs/README.md` (si no existe)

Índice humano breve: una frase con el propósito del sistema y enlaces a los
documentos dueños vigentes. No repite su contenido.

## Flujo por tarea/sprint (ISO/IEC 29110)

1. **Planificar:** qué funcionalidad se documenta y qué evidencia se necesita.
2. **Ejecutar:** actualizar el **documento dueño** del tema mientras se implementa
   (API → `mapa-api.md`; tabla/regla → `modelo-datos.md`; decisión → nuevo ADR;
   supuesto → `supuestos-por-confirmar.md`).
3. **Revisar:** contrastar con el código, las pruebas y el OpenAPI si existe.
4. **Cerrar:** actualizar `docs/sprints/sprint-<n>.md` y, si hace falta, los enlaces
   de `docs/README.md`. La documentación evoluciona de `Pendiente` a `Implementado`
   sin reescribirse.

Prioridad para el MVP, en orden: (1) privacidad y seguridad; (2) comportamiento
funcional y contratos de API; (3) trazabilidad básica de requisitos; (4)
arquitectura suficiente para mantener; (5) mejoras no esenciales.

## Control mínimo de calidad y privacidad

Antes de entregar cambios, comprobar:

- se editó el **documento dueño** del tema; no se creó un documento duplicado;
- los archivos están en `docs/` con extensión `.md` y los enlaces internos funcionan;
- cada afirmación importante tiene respaldo en código, pruebas o una decisión explícita;
- los endpoints documentados coinciden con la implementación y el OpenAPI;
- requisitos con criterios de aceptación comprensibles e identificadores estables;
- ejemplos solo con datos sintéticos; sin datos reales de pacientes, secretos ni credenciales;
- pendientes y riesgos visibles, sin bloquear la entrega por documentación no disponible.

## Estilo

Español técnico, frases breves, enfoque operativo. Preferir listas y tablas
pequeñas. Evitar burocracia, duplicación y plantillas innecesarias. Vincular los
requisitos no funcionales, cuando aplique, con atributos de ISO/IEC 25010
(seguridad, fiabilidad, mantenibilidad, compatibilidad, desempeño); no inventar
métricas: si no hay umbral definido, dejarlo como `Pendiente`.
