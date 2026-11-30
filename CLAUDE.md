# CLAUDE.md — SGDA (Sistema de Gestión de Dietas y Alimentación)

MVP para el área de hotelería del Hospital Militar Central. Monolito modular: React+Vite (frontend) tras Nginx, backend FastAPI + SQLAlchemy 2 síncrono + MySQL 8, archivos en MinIO, proceso trabajador aparte, todo en Docker Compose. La documentación vive en `docs/`; el código, cuando exista, en `backend/` y `frontend/` según la sección 2 de los lineamientos.

## Mapa de contextos del proyecto

Cada documento tiene un rol distinto. **Los tres grandes (LT, API, MD) NO se leen completos**: se consultan por sección (ver proceso).

| Sigla | Documento | Ruta | Para qué sirve | Tamaño |
|---|---|---|---|---|
| CTX | Contexto del proyecto | `docs/contexto-sgda.md` | Qué es el sistema, para quién, qué hace. Orientación inicial. | Corto — leer completo |
| GUÍA | Guía del paquete | `docs/guias/paquetes/<paquete>.md` | Qué construir, en qué orden, con qué restricciones y cuándo está "terminado". Incluye la tabla 0.3 con las secciones exactas a leer en LT/API/MD/SUP. | Medio — leer completo |
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | **Cómo se programa**: arquitectura, capas, transacciones, seguridad, errores, pruebas. | Grande — por sección |
| API | Mapa de API | `docs/api/mapa-api.md` | **El contrato**: rutas, métodos, códigos, formatos. | Grande — por sección |
| MD | Modelo de datos | `docs/modelo/modelo-datos.md` | **Tablas y reglas de negocio.** | Grande — por sección |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | Decisiones ya acordadas con equipo y cliente. | Medio |
| ADR | Decisiones de arquitectura | `docs/adr/` | Las 6 decisiones base (stack, sesión, MinIO, trabajos, avisos, módulos) con sus alternativas descartadas. | Por archivo |
| SUP | Supuestos por confirmar | `docs/supuestos-por-confirmar.md` | Lo que falta confirmar con el cliente (S-01…S-37). | Medio |
| PROTO | Kit del prototipo | `docs/prototipo/` | Fichas de pantalla, convenciones de Figma y móvil. | Por archivo |
| PLAN | Plan de construcción | https://claude.ai/artifact/1gpUa2yHV8nYrEH8i7fBff | Paquetes, reparto, dependencias, orden. | Externo |

**Orden de autoridad cuando algo no cuadra:** respuestas del cliente y supuestos (DT, SUP) → MD (tablas y reglas) → API (contrato) → LT (cómo se programa) → PLAN. Entre dos versiones del mismo tema, manda la más reciente.

## Proceso de implementación asistida por agente

Diseñado para gastar los mínimos tokens posibles: leer poco, destilar una vez, consultar lo puntual por tarea y no reprocesar contexto.

### Fase 0 · Orientación (una sola vez por sesión)
1. Leer `docs/contexto-sgda.md` completo (es corto y orienta todo).
2. Confirmar **qué paquete** se va a implementar (del usuario o del PLAN). Un paquete = una guía en `docs/guias/paquetes/`.

### Fase 1 · Encuadre del paquete (una sola vez por paquete)
3. Leer **completa** la guía del paquete. Es la especificación: objetivo, lista ordenada de tareas, restricciones y criterios de "terminado".
4. De su tabla **0.3 "Documentos fuente"**, anotar las **secciones exactas** citadas de LT/API/MD/SUP. Destilar en un "índice de trabajo" corto (objetivo del paquete + tareas en orden + números de sección a consultar). **Trabajar desde ese índice; no recargar los documentos grandes.**

### Fase 2 · Referencias puntuales (perezoso, por tarea)
5. Para la **tarea actual únicamente**, traer solo lo citado:
   - Localizar con **Grep** el encabezado/endpoint/tabla en el documento grande (`## 7`, `### 2.5`, `/peticiones-extra`, nombre de tabla) y leer con **Read + offset/limit** solo esa sección.
   - **Nunca** leer LT, API ni MD completos.
6. Armar un "mapa de impacto" de 2–4 líneas: tablas de MD que toca, endpoints de API que implementa o afecta, reglas de LT que aplican, supuestos SUP en juego.

### Fase 3 · Implementación (una tarea a la vez)
7. Una tarea → un PR pequeño (idealmente < 400 líneas). Respetar:
   - Capas del módulo (`api/servicio/repositorio/modelos/esquemas/dominio`) y reglas de import (solo servicio público de módulos de nivel inferior; `import-linter`).
   - Una sola tabla escrita por su módulo dueño; `@caso_de_uso`; permiso + alcance; bitácora; idempotencia/`version`; listas con lista blanca de filtros, rango de fechas con tope e índices revisados con EXPLAIN.
8. Pruebas por tarea, incluidos 400/403/409 y cada supuesto con su número en el nombre (`test_s31_...`).

### Fase 4 · Cierre de tarea
9. Recorrer la lista de revisión de **LT §15**; correr `import-linter`, `pytest` y EXPLAIN donde aplique.
10. Documentar con el skill **`documentacion`** (registro del sprint, estado Implementado/Aprobado/Pendiente); anotar supuestos nuevos en SUP en el mismo PR.
11. Commit `tipo(modulo): descripción`; rama de tarea `<paquete>/<slug>` (p. ej. `b1/cancelar-peticion`), sacada de la rama del paquete (ver «Flujo de ramas»).

### Flujo de ramas (por paquete)
- **Rama del paquete:** una por paquete, `paquete/<paquete>` (p. ej. `paquete/b1`). Integra todas las tareas del paquete.
- **Ramas de tarea:** `<paquete>/<slug>` (p. ej. `b1/t7-grupo9`). Se sacan **solo de la rama del paquete**, nunca de otra rama de tarea.
- **Al terminar una tarea:** se fusiona a la rama del paquete. El agente lo hace de forma autónoma (fusión de bajo riesgo entre ramas intermedias).
- **Rama del paquete → `main`:** la decide quien supervisa; el agente **pregunta antes** de fusionar a `main`.
- Una tarea = una rama = un merge a la rama del paquete. No se mezcla el trabajo de dos tareas en una rama ni se encadenan ramas de tarea.

### Reglas de eficiencia de tokens (lo esencial)
- **Leer una vez, destilar, reusar.** CTX y la guía del paquete se leen una vez y se resumen en el índice de trabajo; después se trabaja desde el resumen.
- **LT/API/MD nunca completos.** Grep para ubicar + Read por rango de solo lo citado en la tabla 0.3.
- **Una tarea a la vez.** Cargar solo lo que esa tarea necesita; no precargar el paquete entero.
- **Preferir Grep** a escanear archivos grandes; no re-leer lo ya destilado.

## Reglas transversales (siempre)
- **Datos de pacientes:** solo datos sintéticos en código, pruebas, docs y ejemplos (Ley 1581 de 2012). Nunca datos reales, secretos ni historias clínicas; nunca datos personales en URL, logs, eventos ni trabajos.
- **El servidor es la fuente de verdad**; toda regla se valida en el backend.
- **Supuestos (SUP):** implementarlos tal cual dicen y fáciles de cambiar (parámetro o regla con nombre en `dominio.py`), con su prueba numerada.
- Nombres de dominio en español, iguales al modelo y al glosario.

## Documentación
Para crear o actualizar documentación del proyecto, usar el skill **`documentacion`** (`.claude/skills/documentacion/`): Markdown dentro de `docs/`, datos sintéticos, estados Implementado/Aprobado/Pendiente, registro por sprint.
