# ADR 006 · Monolito modular con módulos por niveles

- **Estado:** Aceptada
- **Fecha:** 29 nov 2026
- **Fuente:** `docs/decisiones-tecnicas.md` (sección «Backend» y «Módulos»); lineamientos técnicos, secciones 1 (principio 5) y 5.

## Contexto

El SGDA es un dominio grande (acceso, cargas, parámetros, programación, convenios, peticiones, consumos médicos, envíos, cierre, liquidación, reportes) que construyen varias personas en paralelo. Hace falta separar responsabilidades y evitar ciclos de dependencias, pero sin el costo operativo de desplegar y coordinar muchos servicios independientes.

## Decisión

**Un solo backend desplegable (monolito), dividido en módulos por dominio organizados en niveles.** Un módulo solo puede depender de módulos de **niveles inferiores**; nunca de su mismo nivel ni de uno superior.

| Nivel | Módulos |
|---|---|
| 0 | `core` |
| 1 | `auditoria`, `acceso`, `archivos`, `inicio` |
| 2 | `cargas`, `parametros` (incluye `PERIODO`) |
| 3 | `programacion`, `convenios` |
| 4 | `peticiones`, `consumos_medicos` |
| 5 | `envios` |
| 6 | `cierre` |
| 7 | `liquidacion`, `reportes` |

Reglas de acoplamiento:

1. De otro módulo **solo se importa su servicio público** (`from sgda.modulos.X import servicio`); nunca sus modelos, repositorio, esquemas ni API.
2. Cada módulo tiene capas fijas: `api.py` (HTTP ↔ servicio), `servicio.py` (casos de uso, permisos, transacciones), `repositorio.py` (SQLAlchemy), `modelos.py`, `esquemas.py` (Pydantic), `dominio.py` (reglas puras, sin framework).
3. **Cada tabla tiene un solo módulo que escribe en ella;** los demás leen o piden el cambio a su servicio.
4. **Solo hacia abajo:** lo que debe fluir hacia un módulo superior se avisa con un evento ([ADR 004](004-cola-de-trabajos-en-mysql.md)).
5. **Registro en vez de importación:** `cargas` no importa lectores e `inicio` no importa resúmenes; cada módulo registra el suyo al arrancar.
6. Nadie arranca bucles, hilos ni tareas al importarse.
7. Las claves foráneas entre módulos sí existen en la base (integridad), aunque el código no cruce módulos.

Las reglas 1 y 4 las verifica **`import-linter`** en la integración continua: un import que las rompa falla la construcción.

## Opciones descartadas

- **Microservicios:** multiplican despliegue, red, transacciones distribuidas y operación para un equipo pequeño y una sola base de datos; el monolito modular da la separación sin ese costo.
- **Monolito sin fronteras (paquetes que se importan libremente):** lleva a ciclos y a que varios módulos escriban las mismas tablas; los niveles + `import-linter` lo impiden de forma automática.
- **Arquitectura por capas técnicas globales** (un paquete de «modelos», otro de «servicios»): dispersa cada dominio y dificulta asignar dueños; aquí la unidad es el módulo de dominio, con sus capas dentro.

## Consecuencias

- Las dependencias forman un grafo acíclico comprobado por CI; el equipo puede trabajar módulos en paralelo con contratos claros (el servicio público de cada módulo).
- Un cambio en una función pública de `servicio.py` se trata como cambio de API y se avisa.
- `PERIODO` vive en `parametros` (nivel 2) porque casi todos necesitan saber si una fecha está en un periodo aprobado; `cierre` cambia su estado llamando al servicio de `parametros`.
- La comunicación entre módulos usa los tres mecanismos del [ADR 004](004-cola-de-trabajos-en-mysql.md) (síncrono, evento, trabajo).
- `core` y `auditoria` se tratan como internos; el resto expone su servicio público.
