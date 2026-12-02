# Plan de construcción del MVP · SGDA

Nov 26, 2026 · @Juan

## Criterio de división

El MVP son los 18 requisitos Must del backlog, el prototipo de Figma (escritorio y móvil) y el mapa de API. El trabajo se divide en **paquetes verticales por rol**: quien toma un paquete hace sus pantallas, sus endpoints y su lógica de punta a punta. Así cada persona habla con un solo usuario del hospital, conoce un solo flujo y casi no necesita coordinarse con las demás.

Los paquetes se ordenan según qué tan fundamental es la información que producen. Primero van los que alimentan el sistema y después los que la consumen o la consolidan:

1. **Base técnica:** la base de datos, el inicio de sesión, los componentes y el motor de cargas. Sin esto nadie puede guardar ni mostrar nada.
2. **Fuentes primarias:** usuarios y roles (Administración TI), catálogo de dietas, menús, franjas y periodos (parámetros de hotelería), programación de dietas (Nutrición) y convenios de médicos (Docencia).
3. **Captura en la operación:** peticiones extra (Enfermería), envíos (contratista), marcaciones y comidas de médicos y formatos de contingencia (hotelería).
4. **Consolidación:** cierre del periodo, novedades, ajustes, liquidación y reportes (hotelería).

Ese orden dice qué se integra primero, no quién espera a quién. Como el modelo de datos (Anexo C del Hito 2) y el mapa de API ya están definidos, todos los paquetes pueden arrancar a la vez, cada uno con datos semilla que imitan lo que producirían los demás. Las únicas esperas reales son los tres primeros días, mientras se arma la base técnica.

## Trabajo repetido entre roles

Revisando las pantallas de Figma, varias se repiten casi iguales en dos o tres roles. Si cada paquete las hiciera por su cuenta, el mismo trabajo se haría varias veces y después habría que mantener copias que se desalinean. La regla es: **quien posee la tabla construye la pantalla una sola vez, configurable por rol (alcance, columnas y acciones), y los demás roles solo la montan en su ruta con su configuración.**

| Qué se repite | Dónde aparece | Qué cambia entre roles | Se construye en |
| --- | --- | --- | --- |
| Peticiones extra: lista, nueva, editar, detalle y cancelar | Nutrición y Enfermería; el detalle también en el contratista | Nutrición ve todas las áreas; Enfermería ve su servicio y el área sale de su sesión; el contratista no edita ni cancela y su seguimiento dice “Vista en cocina” | P4 |
| Detalle de la dieta | Enfermería y contratista | Enfermería pide extras desde ahí; el contratista ve “Qué servir”, las observaciones, el cambio frente a la versión anterior y marca no elaborada o no entregada | P4 (marcas de P5) |
| Ficha del paciente e historial de consumo | Nutrición y Enfermería | Enfermería solo pacientes de su servicio | P3 |
| Consulta de dietas programadas | Historial de dietas de Nutrición, Enfermería y hotelería; Datos del periodo · Programación | Alcance (servicio o todas las áreas), rango de fechas, sección y prioridad | P3 |
| Consulta de peticiones extra | Historial de Nutrición, Enfermería y hotelería; Datos del periodo · Peticiones extra | Alcance y columna de área | P4 |
| Consulta de envíos | Historial de envíos del contratista y de hotelería; Datos del periodo · Envíos | Datos del periodo agrega origen y tardío | P5 |
| Bandeja y detalle de novedades | Nutrición, Enfermería, contratista, Docencia y hotelería | Cada rol ve las que le llegan; Nutrición y Enfermería cierran “muchas peticiones”; solo el líder de hotelería resuelve | P9 |
| Revisar una carga | Revisar carga de Nutrición, Resultado de validación de Docencia y de hotelería (biométrico y contingencia) | Mismo riel, indicadores, filas con error, Corregir fila, Aceptar sugerencias e Incluir; Nutrición además Descartar; el aviso de carga tardía es común | B2 |
| Historial de cargas | Nutrición, Docencia y hotelería (Archivos cargados e Historial de archivos cargados) | Filtro por tipo de archivo | B2 |
| Lista de convenios | Inicio de Docencia y Médicos y convenios de hotelería | Docencia carga el Excel; solo su líder crea, edita y termina; hotelería consulta | P6 |
| Consulta de comidas de médicos | Comidas de médicos, Datos del periodo · Comidas y Comidas del médico | Filtro por médico, columnas de marcación y convenio, indicadores de uso del límite | P7 |
| Exportar a Excel o PDF | Todas las listas e historiales | Solo el contenido | P11 |
| Menú de historiales, Ayuda, notificaciones, avisos y “Salir sin guardar” | Todos los roles | El contenido de cada rol | F1 |
| Mi cuenta y creación de usuarios | Todos los roles; los líderes crean usuarios de su rol | El líder solo ve y crea usuarios de su rol | P1 |

Con esto, la pantalla de hotelería “Datos del periodo” queda como un contenedor con cinco pestañas que monta consultas ya hechas por P3, P4, P5 y P7. Y los tres lectores de archivos (Excel de convenios, biométrico y contingencia) se reducen a escribir la función que lee su formato, porque la pantalla de revisión es común.

## Paquetes de trabajo

Son 14 paquetes: tres compartidos y once por rol, con **64 puntos** desde la actualización del 29 nov (antes 46). El esfuerzo está en puntos relativos (1 punto ≈ un día de trabajo de una persona) y sirve para repartir, no como compromiso de fechas. Cada paquete incluye sus pantallas de escritorio y móvil, sus endpoints, sus tablas y sus datos semilla, según el modelo de datos v1.6 (`docs/modelo/`) y el mapa de API v2.6 (`docs/api/`).

| Paquete | Rol | Requisitos | Puntos | Qué entrega |
| --- | --- | --- | --- | --- |
| **B1 · Base backend** | Todos | RNF-01, RNF-07 | 4 | Proyecto del backend, migraciones de las 60 tablas del modelo v1.1, sesión en cookie con CSRF, permisos (`exigir_permiso`, permisos reservados al líder), bitácora, idempotencia, eventos y trabajos, el proceso trabajador con las tareas programadas, `/configuracion`, `/salud`, Docker Compose con sus secretos (`/run/secrets`, gestor de contraseñas, `gitleaks`) y el control de dependencias (archivos de bloqueo, `pip-audit`, `npm audit`, Dependabot o Renovate) |
| **B2 · Flujo común de cargas** | Nutrición, Docencia y hotelería | RNF-17 | 5 | Backend y pantallas: subir un archivo por carga, filas, observaciones, Revisar carga con su riel, Corregir fila, Aceptar sugerencias, Descartar, Incluir e Historial de cargas; el periodo de cada fila y las cargas tardías de un periodo en revisión (`fuera_del_periodo`, `ya_registrado`); la interfaz donde cada paquete conecta su lector |
| **F1 · Base frontend** | Todos | RNF-11 | 4 | Proyecto React, tokens de Figma, los 20 componentes, cabecera, menú, barra de pestañas, migas, historiales, Ayuda, notificaciones de resultado, avisos (campana con `/notificaciones` para todos los roles), rutas por rol, acciones que solo ve el líder, cliente de la API y el kit de referencia del prototipo en `docs/prototipo/` |
| **P1 · Acceso, cuenta y Administración TI** | Administración TI, líderes y todos | RF-32 | 5 | Ingreso, recuperar contraseña, Mi cuenta, usuarios, roles y permisos con roles líder, creación de usuarios por el líder de cada rol (solo de su rol), permisos por usuario ("Puede cancelar dietas"), historial de usuarios, tiempo de inactividad de la sesión |
| **P2 · Parámetros del contrato y periodos** | Hotelería (líder) | RF-23, RF-24 (abrir) | 5 | Contrato con presupuesto por vigencia; catálogo con código, costos por tiempo de comida (5 decimales) y límite por petición; incrementos de precio e impuestos por concepto, franjas con horario, corte y ventana de dietas (más el refrigerio de médicos), franjas intermedias que genera el sistema, periodos (mensual por defecto) y parámetros (antelación de peticiones, umbral de "muchas peticiones") |
| **P3 · Programación de dietas** | Nutrición clínica | RF-01, RF-02 (publicar), RF-03 | 8 | Lectores de Dinámica y de los dos censos (.xls por secciones con totales de control, sin datos de diagnóstico), pisos, secciones y especialidades, borrador por fecha y franja armado con cargas parciales, Inconsistencias, Comparación con el censo, publicar, retirar y descartar hasta el corte, cancelar una dieta hasta el corte (usuarios de Nutrición con permiso), versión definitiva al corte, lector de las listas por bloques (dieta reconocida con equivalencias de textos que Nutrición enseña, observaciones partidas por tiempo de comida con adicionales detectados, restricciones, Nada vía oral), versiones tardías, criterios de prioridad del líder, ficha del paciente y la consulta de dietas para los tres roles |
| **P4 · Dietas del piso y peticiones extra** | Enfermería y Urgencias, Nutrición | RF-04 | 5 | Dietas del piso por sección, detalle de la dieta, peticiones extra con hora de entrega (Ahora, franja u hora, también franjas intermedias), límites, modificar y cancelar hasta su antelación, petición de dieta con lo que cancela, y la consulta de peticiones para los tres roles |
| **P5 · Despacho y envíos** | Contratista | RF-02 (consulta), RF-05 | 5 | Por despachar por sección con prioridad y observaciones, envío por sección o dieta por dieta con la versión definitiva, envíos tardíos hasta el inicio de la siguiente franja, carga de la contingencia de envíos (PC-02) por el contratista, marcar no elaborada y no entregada con justificación, y la consulta de envíos para contratista y hotelería |
| **P6 · Convenios** | Docencia | RF-09 | 3 | Convenios por médico y mes (cupos de desayuno, almuerzo, cena y refrigerio; fechas de fin de semana y festivo; tipo de menú; especialidad), calendario de festivos (líder de Docencia), lista del mes (Docencia y consulta de hotelería), detalle, nuevo, editar y terminar (solo el líder), historial y lector de los dos Excel de Docencia (listado y novedades del mes, modo novedades o reemplazar) |
| **P7 · Médicos en hotelería** | Hotelería | RF-10, RF-11, RF-12 | 3 | Lector del biométrico, marcaciones, comidas de médicos (registrar, detalle, editar) con su estado frente al convenio (cupo del mes en días hábiles, fechas especiales, menú del soporte o del convenio) y su consulta, incluida Comidas del médico |
| **P8 · Contingencia y datos del periodo** | Hotelería | RF-22 | 3 | Lector de los formatos de contingencia PC-01, PC-02 y PC-03 (sin soportes; el PC-02 lo sube el contratista desde P5), Archivos cargados, Datos del periodo con sus cinco pestañas y la trazabilidad de cada registro |
| **P9 · Cierre, novedades y ajustes** | Hotelería (líder) y quien recibe novedades | RF-24 (cerrar y aprobar), RF-25, RF-29 | 6 | Cierre automático o manual con justificación, las 8 novedades (operativas y de cierre) con sus destinos, bandeja para cada rol, cerrar "muchas peticiones", resolver, ajustes (añadir, anular, modificar) con vista previa, revisión del periodo tras datos tardíos y aprobación |
| **P10 · Liquidación** | Hotelería | RF-26 | 5 | Servicios prestados alimentados por eventos, liquidación de cualquier rango con agrupación (área, sección, franja, concepto, producto, solicitante), precio por tiempo de comida, impuestos, foto provisional y final del periodo, exportación en formato de factura y en matriz, prueba de aceptación con la factura de octubre, inicio · Periodo actual |
| **P11 · Reportes y exportación** | Hotelería y todos | RF-27, RF-28 | 3 | Reportes de desempeño (incluido el plazo de 30 minutos), de consumo (totales diarios, por piso, residentes, costo de ración por paciente-día, proyección del mes) y de presupuesto por vigencia, guardados como datos (envíos tardíos, no elaboradas y no entregadas incluidos), servicio y botón común de exportación a PDF y Excel, historial de reportes |
| **Total** |  | 18 Must | **64** |  |

Los puntos subieron de 46 a 64 (60 con las respuestas del cliente, 3 más con la factura de octubre y el contrato —P2, P10 y P11 +1 cada uno— y 1 más con el formato real de las listas de Dinámica: P3 +1) con las respuestas del cliente del 28 y 29 nov. Lo que más creció: P3 (+2: secciones, cargas parciales, corte, prioridad configurable, ficha del paciente), P4 (+1: hora de entrega y petición de dieta), P5 (+2: envío por sección o dieta, tardíos, no elaborada y no entregada) y P9 (+2: novedades operativas con destinos, ajustes generales, datos tardíos).

### Detalle de cada paquete

Pantallas con los nombres de Figma; endpoints con las rutas del mapa de API; tablas con los nombres del modelo. Cada tabla tiene un solo dueño, que es quien escribe en ella; los demás solo la leen o llaman al servicio del dueño.

| Paquete | Pantallas | Endpoints | Tablas que posee |
| --- | --- | --- | --- |
| B1 | Ninguna | `/auth/me`, `/salud`, `/trabajos/{id}`, `/configuracion`; sesión, CSRF y permisos que usan todos | Crea las 60 tablas; posee `parametro_sistema`, `clave_idempotencia`, `trabajo`, `evento_pendiente`, `latido_trabajador`, `tarea_programada` y `bitacora` |
| B2 | Revisar carga y Resultado de validación (genéricas), Corregir fila, Aceptar sugerencias, Descartar carga, Incluir, Historial de cargas (Nutrición, Docencia, hotelería) | `/cargas`, `/cargas/{id}`, `/observaciones`, `/sugerencias`, `/descartar`, `/aplicar`, `/archivos/{id}` | CARGA, CARGA\_ARCHIVO, CARGA\_ALCANCE, FILA\_CARGA, OBSERVACION\_CARGA, ARCHIVO |
| F1 | Cabecera y Línea del día, menú y pestañas de los 6 roles, historiales, Ayuda, notificaciones, campana de avisos | `/panel` y `/notificaciones` (módulo `inicio`: cada paquete registra su resumen y sus avisos) | Ninguna |
| P1 | Acceso, Cuenta, Administración TI (Inicio, Usuarios, Nuevo, Detalle, Editar, Restablecer, Roles y permisos, Detalle del rol, Historial) y Usuarios de mi rol para cada líder | `/auth/*`, `/cuenta*`, `/usuarios*`, `/roles*` | ROL, PERMISO, ROL\_PERMISO, USUARIO, SESION, CAMBIO\_USUARIO, ENLACE\_RECUPERACION, CONTRASENA\_ANTERIOR |
| P2 | Dietas y menús, Nueva y Editar, Cambiar costo, Franjas (con corte y ventana de dietas), Nueva y Editar franja, Periodos de liquidación, Nuevo periodo, Parámetros | `/menus-dietas*`, `/franjas*`, `GET` y `POST /periodos` | CONTRATO, MENU\_DIETA, COSTO, MENU\_FRANJA, FRANJA, HORARIO\_FRANJA, PERIODO, CAMBIO\_PERIODO |
| P3 | Nutrición: Inicio (franjas de hoy), Cargar archivos, Inconsistencias, Comparación con el censo, Revisar y publicar, Retirar, Versión publicada, Historial de versiones, Prioridad (líder), Ficha del paciente (con Enfermería) · Consulta de dietas (3 roles) | `/programacion*`, `/versiones-programacion*`, `/dietas-programadas*`, `/servicios`, `/secciones/{id}`, `/criterios-prioridad*`, `/pacientes*` | AREA, SERVICIO, SECCION, CRITERIO\_PRIORIDAD, CAMBIO\_PRIORIDAD, CAMA, PACIENTE, REGISTRO\_CENSO, VERSION\_PROGRAMACION, VERSION\_CARGA, DIETA\_PROGRAMADA, OBSERVACION\_DIETA |
| P4 | Enfermería: Dietas del piso · Detalle de la dieta · Peticiones extra, Nueva (con hora de entrega y confirmación de lo que se cancela), Editar, Detalle y Cancelar · Historial de peticiones (3 roles) y Datos del periodo · Peticiones | `/peticiones-extra*` | PETICION\_EXTRA |
| P5 | Contratista: Por despachar por sección, Confirmar envío (sección o dieta), No elaborada, No entregada · Historial de envíos y Datos del periodo · Envíos | `/envios*`, `/marcas-entrega`, `/versiones-programacion/{id}/vista`, `/peticiones-extra/{id}/vista` | ENVIO |
| P6 | Docencia: Convenios vigentes, Detalle, Nuevo, Editar y Terminar (líder), Cargar Excel, Historial · Hotelería: Médicos y convenios | `/convenios*`, `/tipos-convenio`; el lector del Excel dentro de B2 | MEDICO, TIPO\_CONVENIO, CONVENIO, DERECHO\_COMIDA, CAMBIO\_CONVENIO |
| P7 | Hotelería: Comidas de médicos, Nueva, Detalle, Editar, Comidas del médico, Cargar reporte del biométrico, Datos del periodo · Marcaciones y · Comidas | `/medicos*`, `/comidas-medicos*`, `/marcaciones`; el lector del biométrico dentro de B2 | MARCACION, COMIDA\_MEDICO, CAMBIO\_COMIDA |
| P8 | Hotelería: Archivos cargados, Cargar formato de contingencia, Datos del periodo (contenedor), Trazabilidad del registro | `/periodos/{id}/registros*`; el lector de contingencia dentro de B2 | Ninguna propia: crea dietas, envíos y comidas con los servicios de P3, P5 y P7 |
| P9 | Hotelería: Detalle del periodo (actual, en revisión con datos tardíos, listo para aprobar), Cerrar a mano, Bandeja, Detalle y Resolver novedad, Nuevo ajuste, Historial y Detalle del ajuste, Aprobación · Bandeja de novedades de Nutrición, Enfermería, contratista y Docencia | `/periodos/{id}`, `/cerrar`, `/aprobar`, `/novedades*`, `/ajustes*` | NOVEDAD, NOVEDAD\_DESTINO, SEGUIMIENTO\_NOVEDAD, AJUSTE, AJUSTE\_DETALLE |
| P10 | Hotelería: Inicio · Periodo actual, Liquidación del periodo (provisional y final), Liquidación por rango | `/liquidacion*`, `/periodos/{id}/liquidacion*`, `/servicios-prestados`; el resumen de hotelería para `/panel` | SERVICIO\_PRESTADO, LIQUIDACION, LIQUIDACION\_RESUMEN |
| P11 | Hotelería: Reportes de desempeño, Historial de reportes · botón Exportar de todas las listas | `/reportes*`, todos los `/exportar` | REPORTE |

## Reparto entre el equipo

Los paquetes se agrupan para que cada persona tenga un rol o un tema completo y una carga parecida. Los 64 puntos no se dividen exacto: con 6 personas la carga va de 9 a 13 puntos; con 5, de 12 a 14.

### Con 6 personas (recomendado)

| Persona | Paquetes | Tema | Puntos |
| --- | --- | --- | --- |
| A | F1, P1 | Base frontend, avisos, acceso, líderes y Administración TI | 9 |
| B | B1, B2, P11 | Todo lo compartido del backend: base, trabajador, flujo común de cargas (incluidas las tardías) y exportación; más los reportes de desempeño | 12 |
| C | P2, P3 | Dietas de punta a punta: catálogo, franjas y cortes, y programación con secciones y prioridad | 13 |
| D | P4, P5 | Lo que pasa en el piso y en la cocina: Enfermería, peticiones extra y contratista | 10 |
| E | P6, P7, P8 | Flujo de médicos completo y contingencia (los tres lectores restantes sobre B2) | 9 |
| F | P9, P10 | Cierre del periodo, novedades, ajustes, datos tardíos y liquidación | 11 |

B y C llevan más puntos: la base de B termina en los primeros días y P11 llega al final; C es la fuente de casi todo y conviene que no se parta. A y E pueden apoyar a C con la ficha del paciente y la pantalla de Prioridad si se atrasa.

### Con 5 personas

| Persona | Paquetes | Tema | Puntos |
| --- | --- | --- | --- |
| A | F1, P1, P6 | Base frontend, acceso y líderes, y Docencia (mucha pantalla, poca regla); además, las pruebas de punta a punta | 12 |
| B | B1, B2, P8 | Lo compartido del backend, todas las cargas y la contingencia (el último lector sobre su propio flujo) | 12 |
| C | P2, P3 | Catálogo, franjas y programación | 13 |
| D | P4, P5, P11 | Piso, cocina y reportes de desempeño (que miden sobre todo los envíos) | 13 |
| E | P7, P9, P10 | Comidas de médicos, cierre con novedades y liquidación | 14 |

## Orden de trabajo y dependencias

| Fase | Cuándo | Qué se hace | Quién (6 personas) |
| --- | --- | --- | --- |
| 0 · Arranque | Días 1 a 3 | B1 y F1. Los demás, en paralelo: leen las pantallas de su rol en Figma, escriben sus datos semilla, dejan por escrito el JSON de sus endpoints a partir del mapa de API y piden al hospital un archivo de muestra de lo que van a leer (Dinámica, Excel de convenios, biométrico, contingencia) | Todos |
| 1 · Fuentes | Desde el día 3 | B2, para que los lectores se conecten pronto, y P1, P2, P3 y P6: lo que alimenta al resto se integra primero. Las consultas compartidas (dietas, peticiones, envíos, convenios) se publican como componente apenas funcionan | A, B, C, E |
| 2 · Captura | Desde el día 3, integra después de la fase 1 | P4, P5, P7 y P8 | D, E |
| 3 · Consolidación | Desde el día 3, integra al final | P9, P10 y P11, trabajando desde el inicio sobre un periodo semilla completo | F, B |
| 4 · Prueba de punta a punta | Últimos 2 o 3 días | Un periodo completo con datos de muestra: Nutrición carga y publica, Enfermería pide extras, el contratista confirma envíos, Docencia carga convenios, hotelería carga el biométrico y registra comidas, cierra, carga un dato tardío con el periodo en revisión, resuelve novedades, aprueba y la liquidación coincide con el cálculo manual (RNF-08) | Todos |

Todas las fases de construcción arrancan el día 3. Lo que cambia es el orden en que se integran: un paquete no espera a otro, sino que trabaja con los datos semilla del otro y los cambia por los reales cuando el otro integra. Los lectores de archivos se pueden escribir y probar solos, con el archivo de muestra, antes de que B2 esté listo.

### Qué necesita cada paquete

| Paquete | Necesita de | Mientras tanto usa |
| --- | --- | --- |
| Todos | B1 (tablas, sesión, permisos) y F1 (componentes y cabecera) | Nada: son los primeros 3 días |
| B2 | B1 y F1 | — |
| P1, P2 | Solo la base | — |
| P3 | P2 (catálogo, franjas y cortes) y B2 (para conectar sus lectores) | El catálogo semilla; los lectores se prueban con los archivos de muestra |
| P4 | P3 (ubicación del paciente, versión y prioridad) y P2 (franjas intermedias y ventana de dietas) | Una versión semilla del almuerzo con secciones |
| P5 | P3 (versión definitiva al corte) y P4 (detalle de la dieta y de la petición) | La misma versión semilla ya definitiva; mientras llega el detalle de P4, una pantalla provisional |
| P6 | B2 (para conectar el lector del Excel) | El lector se prueba con el archivo de muestra |
| P7 | P6 (convenios con límite), P2 (franjas) y B2 | Convenios semilla, incluido uno vencido y uno con el límite agotado |
| P8 | B2 y los servicios de P3, P5 y P7 | Servicios simulados hasta que existan; las pestañas de Datos del periodo se montan a medida que cada consulta se publica |
| P9 | Los eventos de P4, P5 y P7 y las cargas tardías de B2 | Un periodo semilla en revisión con una novedad de cada tipo |
| P10 | Los eventos de P5, P7 y P9 y los costos de P2 | Servicios prestados semilla de un mes |
| P11 | Lo que guardan P5, P9 y P10 | El mismo periodo semilla de P9 |

## Reglas para trabajar en paralelo

Seis reglas que evitan la mayoría de las reuniones y los choques:

1. **Lo compartido tiene un solo dueño.** El esquema de la base de datos y el flujo común de cargas son de B; los componentes, la cabecera y las rutas son de A; el servicio de exportación es de quien tenga P11. Si alguien necesita un cambio ahí, lo propone en un pull request y el dueño lo revisa el mismo día.
2. **Cada tabla tiene un solo paquete que escribe en ella** (columna “Tablas que posee”). Los demás la leen o llaman al servicio del dueño. Por ejemplo, la contingencia (P8) no inserta envíos directamente: llama al servicio de envíos de P5. Lo mismo vale para las pantallas: las consultas y pantallas compartidas (ver “Trabajo repetido entre roles”) se hacen una vez, reciben como parámetros el alcance, las columnas y las acciones de cada rol, y quien las necesita las monta sin copiarlas.
3. **El contrato es el mapa de API.** Una ruta, un método o un campo no cambian sin avisar en el canal del equipo, y el aviso dice quién se ve afectado.
4. **Datos semilla iguales a los de Figma.** Los mismos pacientes, camas, médicos, usuarios y periodo (1–15 nov) del prototipo. Así cada pantalla se puede comparar con su diseño y la prueba de punta a punta usa datos que todos conocen.
5. **Cada lector de archivos se conecta al motor de cargas.** El flujo común (B2) se encarga de subir, guardar filas, mostrar la pantalla de revisión, corregir y aplicar; cada paquete solo escribe la función que lee su formato y valida cada fila. Hay cuatro lectores: Dinámica (P3), Excel de convenios (P6), biométrico (P7) y contingencia (P8).
6. **Un paquete está listo cuando:** sus pantallas de escritorio y móvil coinciden con Figma, sus endpoints responden como dice el mapa (incluidos 400, 403 y 409), cada escritura queda en la bitácora y el flujo de su rol se puede hacer completo con los datos semilla.

Una reunión corta de 15 minutos dos veces por semana basta para revisar qué se integró y qué bloquea a alguien.

## Antes de empezar

Estas decisiones conviene cerrarlas el primer día, porque cambian el trabajo de varios paquetes:

| Pendiente | Afecta a | Quién lo resuelve |
| --- | --- | --- |
| Asignar una persona a cada letra y la fecha de entrega del MVP | Todos | Equipo |
| Conseguir archivos de muestra reales o con el formato real: listas y censo de Dinámica (con los títulos de sección), Excel de convenios, reporte del biométrico y formatos de contingencia | B2, P3, P6, P7, P8 | Cada dueño, con el hospital |
| Tarifas del contrato, horarios con su corte, ventana de dietas y límite de envío de cada franja, para las semillas y la liquidación | P2, P10 | C y F, con hotelería |
| Supuestos por confirmar con el cliente en docs/supuestos-por-confirmar.md (17). Resuelto el 29 nov: envíos tardíos hasta el inicio de la siguiente franja normal; cancelar dietas con permiso por usuario, solo Nutrición y hasta el corte de la franja; la contingencia de envíos la sube el contratista | P2, P5 | C, con el cliente |
| Decidido por el cliente (28 nov): no hay verificación en dos pasos en ningún rol | P1 | A |
| Reflejar en Figma lo que cambió (modelo de datos, sección 16): secciones y prioridad, hora de entrega, envío por sección o dieta, no elaborada y no entregada, novedades por rol, ajustes, liquidación por rango, ficha del paciente, usuarios del líder | P1 a P10 | Cada dueño, en su sección de Figma |
| Diseñar las pantallas de datos tardíos en un periodo en revisión (mapa de API, sección 12.1): acciones de carga en el detalle del periodo, aviso de carga tardía, filas que quedan fuera, novedades cerradas por una carga | B2, P3, P8, P9 | B y F |
| Diseñar la pantalla que falta: comida de médico en un periodo aprobado o en revisión, que el backend ya bloquea con 409 | P7 | E |
