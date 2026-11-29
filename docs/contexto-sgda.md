# Contexto del proyecto · SGDA

Ubicación en el repositorio: `docs/contexto-sgda.md`. 29 nov 2026.
Léelo primero: explica qué es el sistema, para quién es y qué tiene que hacer. Las reglas completas están en los documentos de la última sección.

## Qué es

El **SGDA (Sistema de Gestión de Dietas y Alimentación)** es una aplicación web para la hotelería del **Hospital Militar Central (HOMIL)**, en Bogotá. La construye un equipo de estudiantes de la Universidad Nacional (materia de Sistemas de Información). El cliente es el área de hotelería del hospital. La fase actual es construir el **MVP** con su documentación técnica.

## El problema que resuelve

El hospital contrata a una empresa externa (el **contratista**) que cocina y lleva la comida a los pacientes hospitalizados y de urgencias, y a los médicos con convenio. Hoy todo pasa por papel, listas impresas y hojas de Excel:

- Nutrición clínica saca de su sistema (Dinámica) las listas de dietas de cada paciente y se las pasa a la cocina.
- Enfermería pide productos adicionales (una gelatina, un caldo) por fuera de la lista.
- El contratista despacha y nadie registra bien qué salió, cuándo ni si llegó.
- Docencia lleva en Excel los convenios de comida de los médicos residentes e internos.
- A fin de mes, hotelería cruza todo a mano para saber cuánto pagarle al contratista, con errores y sin trazabilidad.

El SGDA junta todo esto en un solo lugar para que **lo que se programa, lo que se envía y lo que se paga coincidan**, y quede registro de quién hizo qué y cuándo.

## Qué tiene que hacer (flujo de un día y de un mes)

1. **Nutrición** carga las listas de dietas de Dinámica y el censo de pacientes. El sistema las lee, avisa lo que no cuadra y arma la programación de cada franja (desayuno, media mañana, almuerzo, onces, cena, refrigerio). Nutrición la publica antes del **corte** (30 min antes de la franja). Al corte, la versión queda **definitiva**.
2. **Enfermería y Nutrición** registran **peticiones extra** (adicionales o un cambio de dieta) con hora de entrega.
3. El **contratista** ve qué tiene que despachar, ordenado por sección y prioridad (niños, adultos mayores, maternidad, UCI, urgencias). Confirma cada envío por sección o dieta por dieta, o marca lo que no se elaboró o no se entregó.
4. **Docencia** registra los convenios de los médicos (cupos de comida por mes). **Hotelería** registra las comidas que consumen y carga el reporte del biométrico (marcaciones).
5. Cuando algo no cuadra (envío sin confirmar, comida sin convenio, muchas peticiones…), el sistema crea una **novedad** y avisa al rol que debe atenderla.
6. Al final del **periodo** (mensual por defecto), el sistema cierra, cruza las fuentes y crea novedades. El líder de hotelería las resuelve, hace ajustes si hace falta y **aprueba**. Con eso sale la **liquidación** (lo que se le paga al contratista) y los reportes.

Regla de fondo: **solo se paga lo confirmado** (lo enviado; las comidas de médicos con marcación y dentro del convenio). Los precios, horarios, cortes y demás reglas del contrato son configurables, no van en el código.

## Para quién es (roles)

| Rol | Qué hace en el sistema |
|---|---|
| Nutrición clínica | Carga listas y censo, publica la programación, cancela dietas (con permiso), configura cortes, prioridad y equivalencias (líder) |
| Enfermería y Urgencias | Consulta dietas y registra peticiones extra |
| Contratista | Despacha, confirma envíos, marca no elaborada o no entregada, sube la contingencia de envíos |
| Docencia | Gestiona los convenios de médicos y el calendario de festivos |
| Hotelería | Comidas de médicos, biométrico, contingencias, parámetros del contrato, cierre, novedades, ajustes, aprobación, liquidación y reportes |
| Administración TI | Usuarios, roles y permisos |

Cada rol (salvo Administración TI) tiene un **líder** con permisos extra. Criterio: lo que viene de una fuente confiable (Dinámica, biométrico, Excel, formato de contingencia) o de la operación del rol lo hace cualquiera del rol; lo que se escribe o cambia directamente en el sistema, solo el líder.

## Qué no es (fuera del MVP)

Rótulos de dietas, chequeos médicos, pedidos institucionales, dieta de acompañante, apoyo de Trabajo Social, soportes en PDF, verificación en dos pasos, quejas (PQD) y aprobación de minutas. No se construyen aunque parezcan fáciles (`docs/supuestos-por-confirmar.md`, «Fuera del MVP»).

## Cuidados que no se negocian

- **Datos de salud.** Dietas, observaciones y restricciones son datos de salud (Ley 1581 de 2012). Del paciente solo se guardan nombre, edad, historia clínica, cama y especialidad; nunca el diagnóstico. Hotelería ve el catálogo, no el detalle clínico.
- **Nunca datos reales** fuera de producción: se trabaja con los datos de ejemplo del prototipo.
- **Nunca datos personales** en URL, registros (logs), eventos ni mensajes.
- **Nada se borra:** se anula, se cierra la vigencia o se ajusta, y toda escritura queda en la bitácora.
- **El servidor decide** todas las reglas; la interfaz solo avisa.
- Si algo depende de un **supuesto** sin confirmar (S-01 a S-37), se implementa tal como dice, fácil de cambiar y con su prueba.

## Cómo está construido (resumen)

React + Vite en el navegador; Nginx; backend en Python con FastAPI como monolito modular por niveles; MySQL 8; MinIO para archivos; un proceso trabajador para tareas pesadas, eventos y tareas programadas. Todo con Docker Compose. Diseño en Figma (escritorio 1440 px y móvil 390 px). El trabajo está dividido en paquetes (B1, B2, F1, P1 a P11), cada uno dueño de sus tablas, endpoints y pantallas.

## Dónde está cada cosa

| Necesitas | Documento |
|---|---|
| Reglas del negocio y tablas | `docs/modelo/modelo-datos.md` (sección 2 = reglas) |
| Endpoints, permisos por rol, errores | `docs/api/mapa-api.md` |
| Cómo se programa (capas, transacciones, seguridad, pruebas) | `docs/guias/lineamientos-tecnicos.md` |
| Qué se decidió y qué respondió el cliente | `docs/decisiones-tecnicas.md` |
| Lo que falta confirmar | `docs/supuestos-por-confirmar.md` |
| Guía de tu paquete | `docs/guias/paquetes/` |
| Pantallas y reglas de diseño | Figma (Sisinfo project) y `docs/prototipo/` |
| Paquetes, reparto y orden de trabajo | Plan del MVP: https://claude.ai/artifact/1gpUa2yHV8nYrEH8i7fBff |

Si dos documentos no coinciden, manda el más reciente y lo que respondió el cliente. Si ninguno lo dice, **no inventes una regla de negocio: pregunta**.
