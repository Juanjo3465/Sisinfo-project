# Modelo de datos del SGDA

Ubicación en el repositorio: `docs/modelo/modelo-datos.md`. Los supuestos que faltan por confirmar con el cliente están en `docs/supuestos-por-confirmar.md`. Versión 1.6.1 · 29 nov 2026 (dietas combinadas y registros dobles; respuestas del cliente; formatos reales del censo, de los convenios y de las listas de Dinámica; factura actual de octubre y contrato de alimentación 2026-2030; corte y peticiones a cargo de Nutrición).

Documentación de las tablas de MySQL del MVP. Parte del modelo entidad-relación del Hito 2 (Anexo C), construido a partir del prototipo, y le suma las respuestas del cliente del 28 y 29 de noviembre y lo que pide la implementación: tipos, nulos, claves, índices, estados, dueños y tablas técnicas. Va con los lineamientos técnicos (`docs/guias/lineamientos-tecnicos.md`) y el mapa de API (`docs/api/mapa-api.md`).

> Este modelo cambia varias cosas del prototipo de Figma (secciones, franjas intermedias, envíos por sección o dieta, estados "no elaborada" y "no entregada", novedades operativas, ajustes, roles líderes, liquidación por rango). Como la base de datos sigue a la interfaz, esas pantallas había que reflejarlas en Figma; la sección 16 lista lo que cambia, y quedó hecho el 29 nov en escritorio y móvil (`docs/prototipo/figma-cambios-29nov.md`).

---

## 1. Convenciones

| Tema | Regla |
|---|---|
| Motor | MySQL 8, InnoDB, `utf8mb4`, collation `utf8mb4_0900_ai_ci` |
| Nombres | `snake_case`, tablas en singular; clave primaria `id`; claves foráneas `<tabla>_id` o el papel que cumplen (`registrada_por`) |
| Identificadores | `BIGINT UNSIGNED AUTO_INCREMENT` en tablas de alto volumen (filas de carga, dietas, observaciones, peticiones, marcaciones, servicios prestados, bitácora, eventos, trabajos); `INT UNSIGNED` en las demás |
| Instantes | `DATETIME(6)` en **UTC**, terminados en `_en` |
| Fechas de servicio | `DATE` en fecha **local** de Bogotá |
| Horas del día | `TIME` |
| Dinero | Precios unitarios `DECIMAL(14,5)` (el contrato los trae con decimales, p. ej. 12.492,55159); valores por línea y totales `DECIMAL(16,5)`; se redondea a pesos solo al presentar el total de una liquidación o factura, nunca por línea |
| Estados y catálogos cortos | `VARCHAR(30)` con `CHECK`, en `snake_case` sin tildes; la interfaz muestra el texto del glosario |
| Textos | `VARCHAR` con longitud definida; `TEXT` para justificaciones y observaciones largas; `JSON` para datos semiestructurados |
| Edición concurrente | Tablas editables con `version INT UNSIGNED NOT NULL DEFAULT 1` |
| Borrado | Nunca `DELETE` en datos del negocio. "Eliminar" es anular o cerrar vigencia. Solo se depuran tablas técnicas |
| Claves foráneas | Siempre declaradas, también entre módulos, con `ON DELETE RESTRICT` |
| Únicos condicionales | Columna generada `STORED` que vale `NULL` cuando la regla no aplica, con índice `UNIQUE` (MySQL permite varios `NULL`) |
| Dueño | Cada tabla tiene un solo módulo que escribe en ella |

En las tablas: **N** = admite nulo; **UK** = único; **FK** = clave foránea; **CK** = `CHECK`.

---

## 2. Reglas del negocio que dan forma al modelo

### 2.1 Fuentes confiables, roles y líderes

- Cada rol (salvo Administración TI) tiene un **rol líder** con todos sus permisos más los reservados. A un líder solo lo crea Administración TI; el líder solo crea usuarios de su rol.
- Lo que viene de una **fuente confiable** (listas y censo de Dinámica, reporte del biométrico, Excel de convenios, formatos de contingencia) o de la **operación propia del rol** (confirmar envíos, subir la contingencia de envíos, marcar no elaborada o no entregada, digitar comidas de médicos, corregir inconsistencias de una carga) lo hace cualquier usuario del rol. Lo que se agrega o modifica directamente en el sistema lo hace el líder. Las peticiones extra quedan fuera del criterio.
- Permiso por usuario (no por rol): cancelar dietas (`dietas.cancelar`), que se otorga a usuarios de Nutrición al crearlos.
- Reservado al líder: en Nutrición, los criterios de prioridad y su orden, el **corte** de cada franja (cuándo la versión pasa a definitiva), la **ventana de dietas** y los parámetros de las peticiones extra (antelación para modificarlas y umbral de "muchas peticiones") (supuesto S-27); en Docencia, el formulario de convenios y el calendario de festivos; en hotelería, parámetros del contrato (contrato y presupuesto, catálogo, precios, impuestos, incrementos, franjas y sus horarios, plazo de entrega de las solicitudes extra), cerrar el periodo a mano, ajustes, resolver novedades que afectan la liquidación y aprobar el cierre; en todos, crear usuarios de su rol.

### 2.2 Franjas e intermedias

- **Todo es configurable:** el líder de hotelería configura las franjas, sus horarios y los plazos del contrato; el líder de Nutrición, el corte, la ventana de dietas y los parámetros de las peticiones (S-27). Las semillas traen los valores del contrato 2026-2030 (anexo técnico 1, numeral 4), y cada cambio queda con vigencia y motivo.
- Franjas de **pacientes** (semillas): desayuno 07:00–08:30, nueves (media mañana) 10:00–10:30, almuerzo 12:00–13:30, onces 15:00–15:30, comida (cena) 17:30–19:00, refrigerio nocturno 19:30–20:00. Tienen **corte** (antelación antes del inicio; valor inicial **30 minutos**, S-24).
- Franjas de **médicos residentes e internos** (semillas, `aplica_a = medicos`): desayuno 06:00–08:30, almuerzo 12:00–14:30, comida 17:30–19:30, refrigerio 20:00–21:00. No tienen corte.
- No todas las dietas tienen todas las franjas (`menu_franja`): por contrato, las onces son solo para diabéticos, pediatría y quien indique Nutrición; el refrigerio nocturno, para las dietas de seis tiempos (diabética, renal diabética).
- El sistema crea y mantiene **franjas intermedias** (`tipo = intermedia`) para cada hueco entre dos franjas consecutivas y para los extremos del día (00:00 al desayuno y fin de la cena a 24:00). No guardan horario: se calcula con las vecinas. Nadie las edita.
- Las dietas de las listas solo caen en franjas normales; las peticiones extra caen en la franja (normal o intermedia) de su hora de entrega.
- En una franja intermedia se puede pedir **cualquier adicional**, pero **ninguna dieta**.
- Cada franja normal de pacientes tiene, configurables por el líder de Nutrición (`regla_franja`):
  - **Corte:** minutos antes del inicio en los que la versión vigente pasa a definitiva y se cierra la carga de listas. Semilla: 30 minutos.
  - **Ventana de dietas:** minutos después del fin de la franja en los que todavía se puede pedir una dieta para esa franja (petición de dieta adicional). Semillas del contrato: desayunos hasta las 09:00 (30 min), almuerzos hasta las 15:00 (90 min), cenas hasta las 19:00 (0 min).
- **Límite de envío tardío:** los envíos de una franja se aceptan hasta el **inicio de la siguiente franja normal de pacientes** (configurada por el cliente; nunca una intermedia ni una franja de médicos). Para la última franja del día, hasta el inicio de la primera del día siguiente. No se configura aparte: sale del orden de las franjas.

- **Comidas de médicos aparte:** sus franjas son solo de médicos (`aplica_a = medicos`), con horario y costo propios; el refrigerio de médicos es distinto del refrigerio nocturno de pacientes. Las comidas de médicos no usan nada de la lógica de dietas: no tienen corte, versiones, ventana de dietas, envíos, límite de envío ni franjas intermedias. Se registran por hotelería (formulario o contingencia PC-03) y se confirman con el biométrico.

### 2.3 Programación, cortes y versiones

- La programación es por **fecha y franja**. Cada publicación es una versión nueva.
- Una versión se arma con **varias cargas parciales**: cada lista de Dinámica dice en sus títulos qué secciones o pisos trae, y al publicar la versión nueva es la anterior con solo esas secciones reemplazadas.
- No hay dietas sueltas: una dieta solo cambia con otra carga o con una petición extra que pida una dieta.
- **Cancelar una dieta:** la puede cancelar un usuario con el permiso `dietas.cancelar`, que no viene con el rol sino que se otorga a cada usuario al crearlo (sección 4, `usuario_permiso`). Se cancela hasta el **corte** de la franja (cuando la versión pasa a definitiva), con justificación, y solo si no está enviada ni marcada. Cancela también sus observaciones; las peticiones extra del paciente siguen. No se liquida y el contratista recibe el aviso.
- Nutrición carga, descarta (antes de publicar), publica y retira **hasta el corte** de la franja (salvo las cargas tardías de un periodo en revisión, sección 2.9, que no tienen corte). Al llegar el corte, la versión vigente pasa a **definitiva** y solo con ella se pueden confirmar envíos.
- Las listas traen, por paciente, la dieta, **observaciones** y **restricciones** en texto libre. De las observaciones salen los adicionales del catálogo pedidos con la dieta, que se cobran aparte (sección 2.3.1).

### 2.3.1 Listas de Dinámica (formato real)

Se vieron fotos de la lista impresa «SOLICITUD DE DIETAS…» del HOMIL; el archivo digital que exporta Dinámica aún no se ha visto (supuesto S-28). El lector se diseña sobre esta estructura y se ajusta con el archivo:

- **Encabezado:** logo del hospital y título; se ignora.
- **Sección:** fila de título «TRIANGULO: 05C QUINTO CENTRAL» (código y nombre, como en el censo). Se reconoce por el código.
- **Bloque por paciente:** filas «Cama», «Paciente» (nombre y apellido en mayúscula), «Área de servicio», «Fecha»; luego una tabla con las columnas **Dieta**, **Observaciones**, **Restricciones** y **Espacio Servicio de Alimentos**.
- **Paciente:** la lista no trae historia clínica ni número de ingreso. Se identifica por la **cama** en el censo de su área que usa la franja (el más reciente antes del corte); el nombre se compara, normalizado, solo como control. Cama que no está en el censo o nombre que no coincide → `diferencia_censo`, que Nutrición corrige (S-29).
- **Varios registros por paciente:** si un paciente trae dos o más bloques «Fecha / Dieta» (cama 91002: HIPOGRASA del 5 de mayo y NADA VIA ORAL del 4 de mayo), cada bloque es **algo programado aparte**: se crea una dieta por bloque, cada una con sus observaciones y restricciones, y cada una se envía y se cobra por separado (`dieta_programada.registro`, S-30).
- **Fecha:** fecha y hora de la orden en texto («4 de mayo de 2026 15:43»); puede venir vacía. Se guarda en `ordenada_en`.
- **Dieta combinada:** dentro de una misma celda, los términos separados por « / », por renglones o por espacios son **una combinación** («BLANDA / HIPOGLUCIDA O HIPOCALORICA / HIPOSODICA»; CICO05 con «NORMAL TODO COCIDO» y «BLANDA CLARA» en dos renglones; «BLANDA TODO COCIDO»). Se cobra **la que más vale** en la franja: el ítem de mayor costo vigente para esa fecha y franja entre los que tienen esa franja; si empatan, el primero del texto (S-31).
  - **Cómo se parte el texto:** los nombres de dieta tienen varias palabras («HIPOGLUCIDA O HIPOCALORICA», «BLANDA SUAVE TRASTORNO DE DEGLUCION»), así que el lector no corta en cada espacio: busca primero los nombres conocidos **más largos** (catálogo, códigos y `equivalencia_texto`) y toma como separador lo que queda entre ellos. Así «NORMAL TODO COCIDO» se reconoce como NTC (ítem con precio propio) y no como NORMAL + TODO COCIDO.
  - **Términos:** cada término es una dieta del catálogo (tipo `dieta` en `equivalencia_texto`, por ejemplo HIPOGLUCIDA O HIPOCALORICA → DIABETICA II ó HIPOCALORICA) o una **derivación** que no se cobra (tipo `derivacion`: TODO COCIDO, SUAVE, TRASTORNO DE DEGLUCION). Un término desconocido genera `dieta_no_reconocida` con el nombre más parecido como sugerencia; al corregirlo, Nutrición puede guardar la equivalencia y el término queda aprendido.
  - **Nada vía oral combinada con otra dieta** (CICO08): por la regla, se cobra la otra dieta; la carga lo muestra como aviso para que Nutrición lo revise, sin bloquear (S-31).
  - El texto original se guarda en `dieta_texto` y es lo que ve el contratista; las dietas reconocidas, en `dietas_reconocidas`.
- **Nada vía oral:** ítem del catálogo con `sin_servicio`: no se prepara, no se envía ni se cobra; aparece en Por despachar como «NVO». Sus adicionales (por ejemplo, «1 botella de agua para entregar a la jefe de enfermería») sí se envían y se cobran (S-33).
- **Observaciones:** texto libre que mezcla adicionales con su tiempo de comida («DESAYUNO: INCLUIR CALDO», «ALMUERZO Y CENA: + PALETA DE AGUA», «ONCES: FRUTA»), instrucciones de preparación o entrega («LLEVAR LOS ALIMENTOS CALIENTES», «PORCIONES PEDIATRICAS», «CONFIRMAR CON JEFE ANTES DE PASAR»), aislamientos («AISLAMIENTO AMARILLO - PROTECTIVO»), marcas («***PQD***») y acompañantes («ENTREGAR DIETA NORMAL PARA ACOMPAÑANTE», Should SH-04). El lector:
  - parte el texto por los prefijos de tiempo de comida (equivalencias de tipo `franja`: DESAYUNO, NUEVES, MEDIA MAÑANA, ALMUERZO, ONCES, CENA, COMIDA, REFRIGERIO); lo que no tiene prefijo vale para todas las franjas;
  - guarda en cada dieta solo las partes de su franja más las generales (`observaciones`);
  - busca en esas partes los adicionales del catálogo por nombre, código o equivalencia de tipo `adicional` («BOTELLA DE AGUA», «PALETA», «GELATINA», «CALDO»), con la cantidad si viene («1 BOTELLA»), y crea un `observacion_dieta` por cada uno, que se cobra. La carga muestra los adicionales detectados para que Nutrición los revise; no bloquea. Lo que no se reconoce queda solo como texto y no se cobra (S-32).
- **Onces por observación:** si la dieta no tiene onces (`menu_franja`) y una observación pide algo para las onces («DAR ONCES», «ONCES: FRUTA»), el paciente entra en la versión de onces con `sin_dieta = true`: solo se envían y cobran los adicionales pedidos (S-36).
- **Restricciones:** texto libre («NO LÁCTEOS, NO JUGOS ÁCIDOS», «1 LIQUIDO»). Se guarda en `restricciones` y se muestra con la dieta; no se cobra.
- **Área de servicio:** ESTANCIA GENERAL, CUIDADOS INTENSIVOS CORONARIOS, GINECO-OBSTETRICIA, CUIDADOS INTENSIVOS MÉDICOS (ADULTOS)… No siempre coincide con la sección (la cama 40301 está en 04S CUARTO SUR con área de UCI médicos; CICO08 está en UCI con estancia general). Se guarda como catálogo `area_servicio` para consultas y reportes, y **no cambia la prioridad**, que sigue saliendo de la sección y la edad (S-34).
- **Espacio Servicio de Alimentos:** columna en blanco donde el servicio de alimentos escribe a mano (en las fotos: «Kiwi + Paleta», «Sabele + Helado»). No se lee ni se modela en el MVP (S-35, deuda).
- **Datos sensibles:** dieta, observaciones y restricciones son datos de salud (Ley 1581, datos sensibles). Se guardan porque el contratista los necesita para preparar y entregar; solo los ven Nutrición, Enfermería y el contratista, y no salen en los reportes de hotelería, que usan solo la dieta del catálogo.

### 2.4 Secciones y prioridad

- Jerarquía: área (hospitalización o urgencias, según el censo que la trae) → servicio (**piso**) → **sección** (triángulo o unidad) → cama. La sección viene en el censo y en las listas como una fila de título con **código y nombre** (`02C UCI POS QUIRURGICA`, `12S DOCE SUR`): los dígitos del código son el piso y la letra el triángulo (C, N, S).
- Enfermería y Nutrición **no están atadas a un piso ni a una sección**: ven y piden para todos los pacientes; los filtros por piso y sección son solo de consulta.

### 2.4.1 Censos

- Hay dos censos: **hospitalización** y **urgencias**. Cada uno se genera tres veces al día (mañana, mediodía y noche), sin hora fija; la hora de generación viene en el encabezado del archivo.
- Cada franja usa el **censo más reciente de su área generado antes de su corte**. Con los horarios actuales queda: censo de la noche → desayuno del día siguiente; de la mañana → media mañana y almuerzo; del mediodía → onces y cena (confirmado por el cliente).
- Formato real (censo de hospitalización, «CENSO POR TRIANGULO»): Excel 97-2003 (.xls binario), una hoja, unas 500 filas. Encabezado con la fecha y hora de generación; fila de columnas; por cada sección, una fila de título (código y nombre), sus pacientes y una fila «CANTIDAD PACIENTES · sección · n»; al final «CANTIDAD PACIENTES HOSPITALIZADOS · n». El lector compara esos totales con lo leído y rechaza la carga si no cuadran.
- Columnas: CAMA, INGRESO (número de ingreso al hospital), HISTORIA, NOMBRE DEL PACIENTE (nombre y apellido), EDAD (0 para bebés), CAT, GRAD, FUERZA, FECHA/ING, DIAS, ESPECIALIDAD, COD DIAG, DIAGNOSTICO. Se usan cama, ingreso, historia, nombre, edad, fecha de ingreso y especialidad; **CAT, GRAD, FUERZA, DIAS, COD DIAG y DIAGNOSTICO no se guardan en la base** (datos militares y de salud que el SGDA no necesita). El archivo original sí se guarda completo, y solo Nutrición lo descarga.
- Camas: texto, con formato distinto según la unidad: UCI `CIPO16`, `CIME29`, `CICO03`; neonatos `41001`; pisos `122701`. Se guardan como texto aunque parezcan números (Excel las trae a veces como número y a veces como texto).
- La prioridad la configura el **líder de Nutrición** con una lista ordenada de **criterios de prioridad**. Cada criterio es de edad o de secciones; el líder decide qué secciones tienen prioridad (asignándolas a un criterio) y el orden de los criterios.
- Criterios por defecto, en este orden: Niños (menores de 18), Adultos mayores (60 o más), Maternidad (Cuarto Sur), UCI (secciones que empiezan con "UCI") y Urgencias (secciones que empiezan con "URG"). Las edades de los criterios de edad son fijas; Neonatos queda cubierto por Niños.
- Un criterio de secciones puede tener un patrón de nombre: las secciones nuevas que vengan en el censo con ese patrón quedan asignadas solas. El líder puede asignar o quitar secciones a mano y crear criterios nuevos.
- Una dieta o petición toma el criterio activo de menor orden que le aplique (edad del paciente o sección) y guarda ese **orden de prioridad**; vacío si no aplica ninguno. Se copia al crear el registro: un cambio de configuración vale para lo que se cree desde ese momento (las siguientes versiones de la programación lo recogen).

### 2.5 Peticiones extra

- Hora de entrega: "Ahora", una franja (su hora de inicio) o una hora concreta. Define la franja (normal o intermedia).
- Se modifican o cancelan hasta la hora de entrega menos la **antelación general** (minutos configurables por el líder de Nutrición, S-27); "Ahora" no se modifica.
- Una petición por paciente, producto, fecha y franja (sin contar las canceladas). Límite de cantidad por petición, propio de cada producto.
- Una petición puede pedir una **dieta** (se liquida como adicional, subcategoría "dieta adicional"). Solo para una franja normal, desde su corte hasta el fin de la franja más su ventana de dietas (antes del corte, el cambio se hace con la lista). Reemplaza las dietas de la lista del paciente en esa franja (todos sus registros) y cancela sus observaciones y las demás peticiones del paciente en esa franja. Si la dieta de la lista ya se envió, se permite con justificación y genera novedad. Un solo cambio de dieta por paciente y franja.
- Con 3 productos distintos (umbral configurable) del mismo paciente en la misma franja, salta la novedad "muchas peticiones extra".

### 2.6 Envíos y entregas

- Un envío es un conjunto confirmado de dietas, observaciones y peticiones: de una sección completa o dieta por dieta. Cada elemento está en un solo envío. Solo existe si se confirmó.
- El contratista marca, uno por uno y con justificación: **no elaborada** (antes de enviar; nunca se liquida) y **no entregada** (después de enviar; se liquida o no según cómo se cierre su novedad).
- **Envío tardío:** el que se confirma después del **fin de la franja** a la que corresponde. Se acepta hasta el inicio de la siguiente franja normal; después ya no se puede confirmar en el sistema y queda la novedad `envio_sin_confirmar`. Las peticiones de una franja intermedia tienen el mismo límite: el inicio de la franja normal que la sigue.
- **Contingencia de envíos:** si el sistema no está disponible, el contratista anota los envíos en el formato PC-02 y **él mismo lo sube** (cualquier usuario del contratista; es fuente confiable de su propia operación). Los formatos de dietas (PC-01) y de comidas de médicos (PC-03) los sube hotelería.

### 2.7 Novedades

| Tipo | Momento | Llega a | Resuelve |
|---|---|---|---|
| `muchas_peticiones` | Operativa, al registrar | Nutrición, Enfermería, hotelería | Nutrición o Enfermería: cerrarla o cancelar peticiones (si se cancelan todas, se cierra sola) |
| `cambio_dieta_enviada` | Operativa, al registrar | Nutrición, contratista, hotelería | Líder de hotelería |
| `no_elaborada` | Operativa, al marcar | Nutrición, hotelería | Líder de hotelería (cierre informativo: no se liquida) |
| `no_entregada` | Operativa, al marcar | Nutrición, hotelería | Líder de hotelería: se paga o no se paga |
| `envio_sin_confirmar` | Operativa, al iniciar la siguiente franja normal | Contratista, hotelería | Se cierra sola si el contratista sube la contingencia de envíos que la cubre; si no, el líder de hotelería: se paga (con ajuste) o no |
| `comida_sin_convenio` | De cierre | Docencia, hotelería | Líder de hotelería (informativa: no se liquida) |
| `comida_sobre_limite` | De cierre | Docencia, hotelería | Líder de hotelería (informativa: no se liquida). Incluye las comidas de fin de semana o festivo sin fecha especial |
| `diferencia_biometrico` | De cierre (comida sin marcación) | Hotelería | Líder de hotelería: se confirma con ajuste o no se paga |

No se aprueba un periodo con novedades abiertas.

### 2.8 Periodo

- Duración configurable por el líder de hotelería; por defecto, **mensual**.
- `abierto` → `cerrando` → `en_revision` → `aprobado`. Se cierra **solo** al terminar su última fecha, o antes **a mano** por el líder de hotelería con justificación.
- En `en_revision` se pueden subir datos tardíos de fuentes confiables (listas, contingencias, convenios, biométrico) cuyas fechas caigan dentro del periodo; el cruce se vuelve a correr para lo afectado. Aprueba el líder de hotelería.
- Nada se escribe en un periodo `aprobado`.

### 2.9 Datos tardíos en un periodo en revisión

Lo que no se subió a tiempo se puede subir mientras el periodo esté en `en_revision`, solo por **fuentes confiables** y con fechas del periodo. Lo sube **cualquier usuario del rol dueño de la fuente**, igual que en un periodo abierto: Nutrición (listas y censo), Docencia (Excel de convenios), el contratista (contingencia de envíos PC-02) y hotelería (biométrico y contingencias de dietas PC-01 y de comidas de médicos PC-03). Enfermería no tiene archivos propios: sus peticiones que faltaron se corrigen con un ajuste. Lo demás (digitar, editar, confirmar envíos, peticiones, formularios) queda cerrado; lo que no tenga fuente se corrige con un ajuste.

| Dato tardío | Cómo entra | Qué hace el sistema |
|---|---|---|
| Lista de Dinámica que no se subió | Carga de Nutrición con fecha y franja del periodo | Crea una versión `tardia` que nace `definitiva`, solo con las secciones que la franja no tenía o que no tienen nada enviado. Las filas de secciones con envíos quedan como observación `seccion_ya_enviada` (se corrigen con ajuste). Sus dietas quedan sin enviar: si se sirvieron, se demuestra con contingencia de envíos o con ajuste |
| Censo que no se subió | Carga de Nutrición | Solo actualiza pacientes y secciones para las cargas tardías de listas |
| Envíos (contingencia PC-02) | Carga del contratista | Crea los envíos con `origen = contingencia` y `tardio = true`. Un elemento ya enviado (en el sistema, por otra contingencia o por ajuste) queda como observación `ya_registrado` |
| Dietas (contingencia PC-01) | Carga de hotelería | Igual que una lista tardía, con `origen = contingencia` |
| Comidas de médicos (contingencia PC-03) | Carga de hotelería | Crea las comidas; una comida que ya existe para el médico, la fecha y la franja queda como `ya_registrado` |
| Convenios | Excel de Docencia | Crea, modifica o termina convenios del mes elegido. La carga es tardía si ese mes toca un periodo en revisión. Se vuelve a calcular el estado frente al convenio de las comidas de los periodos no aprobados; las de un periodo aprobado no cambian |
| Biométrico | Carga de hotelería | Crea las marcaciones y confirma las comidas que no tenían |

Toda carga tardía queda con `tardia = true` y, al publicarse o incluirse, lanza el trabajo **`revisar_periodo`** sobre las fechas que toca:

1. Vuelve a correr las reglas de novedades de cierre y de `envio_sin_confirmar` en esas fechas.
2. Crea las novedades que aparecen (por ejemplo, dietas de una lista tardía sin envío).
3. Cierra solas, con estado `cerrada` y una observación del sistema ("Resuelta por la carga tardía pc02_27oct.xlsx"), las novedades **abiertas** que ya no aplican (una comida que ahora tiene marcación, un envío que llegó por contingencia).
4. No toca las novedades ya resueltas por el líder. Si la carga tardía las contradice (por ejemplo, un envío por contingencia de algo que se resolvió "no se paga"), crea una novedad nueva para que el líder decida; nada se liquida dos veces gracias a `clave_origen`.
5. Al terminar, el detalle del periodo muestra cuántas novedades nuevas y cerradas dejó la carga.

Mientras corre, el periodo no se puede aprobar (409 `tarea_en_curso`). Si al terminar quedan novedades abiertas, el periodo sigue `en_revision`.

### 2.10 Liquidación

- Solo se liquida lo confirmado: dietas, observaciones y peticiones **enviadas** (no las no elaboradas; las no entregadas según su novedad), y comidas de médicos **con marcación y dentro del convenio**. Lo que sale del convenio se guarda para análisis, sin pagarse.
- Cada cosa servida es una fila de `servicio_prestado`. La liquidación de cualquier rango (día, semana, desde-hasta, periodo) es una suma agrupada por área, sección, franja, concepto, producto, especialidad o solicitante. Al aprobar, se guarda la foto final.
- **Precio por ítem y franja:** una dieta tiene un precio distinto en cada tiempo de comida (blanda: desayuno 11.899,44; nueves 5.778,58; almuerzo 19.716,45; comida 18.308,53). Los menús de médicos también van por franja. Los adicionales tienen un solo precio (sin franja).
- **Derivaciones** (todo cocido, PET scan, blanda suave, trastorno de deglución, alta en fibra, con o sin sal, consistencia) no se cobran aparte, salvo las que el contrato tiene como ítem con precio propio (NORMAL TODO COCIDO, BLANDA PEQUEÑA). En una **dieta combinada** se cobra la de mayor costo en la franja; dos **registros** del mismo paciente se cobran cada uno (supuestos S-19, S-30 y S-31).
- **Impuestos:** un porcentaje por concepto, configurable por el líder de hotelería con vigencia (por ejemplo, impuesto al consumo del 8 % en los menús de residentes e internos; 0 % en dietas de pacientes). La liquidación muestra subtotal, impuesto y total.
- **Incrementos de precios** (IPC anual, otrosíes): el líder de hotelería aplica un porcentaje a todo el catálogo o a una categoría desde una fecha; el sistema crea los costos nuevos con ese motivo y cierra los anteriores.
- **Ajustes de valor:** además de añadir, anular o modificar registros, el líder de hotelería puede registrar un ajuste solo de valor (concepto, monto positivo o negativo, observación), como los que hoy se suman a mano a la factura.
- **Presupuesto:** el contrato guarda su valor total y su valor por vigencia anual; el sistema muestra lo ejecutado y el saldo de cada vigencia.
- **Prueba de aceptación (RNF-08):** con las cantidades de la factura de octubre 2026 (`FACTURA_OCT.xlsx`) y sus precios, el sistema debe dar los mismos totales.
- Reportes: se guardan como datos los de periodos cerrados y el último del periodo actual. Los que hoy hace hotelería en Excel y debe dar el sistema:
  1. Matriz del mes: días × (dieta y tiempo de comida), con cantidades y valores (base de la factura).
  2. Totales diarios por tiempo de comida y su promedio diario.
  3. Por piso (servicio) y por área (hospitalización y urgencias).
  4. Residentes e internos por día y comida, con su impuesto.
  5. Costo de la ración diaria por paciente: valor del día entre camas ocupadas según el censo.
  6. Proyección del mes: total a la fecha, promedio por día y total si se mantiene el ritmo.
  7. Ejecución del presupuesto por vigencia: valor, ejecutado y saldo.
  8. Factura en el formato de hotelería: "DESAYUNO DIETA BLANDA (BL)", valor unitario, cantidad y total, por secciones (dietas, residentes con impuesto, adicionales) y total.
  9. Indicador de oportunidad: peticiones extra enviadas dentro del plazo del contrato (30 minutos, configurable).

---

## 3. Mapa de tablas

| Módulo (nivel) | Tablas | Paquete |
|---|---|---|
| `core` (0) | `parametro_sistema`, `clave_idempotencia`, `trabajo`, `evento_pendiente`, `latido_trabajador`, `tarea_programada` | B1 |
| `auditoria` (1) | `bitacora` | B1 |
| `acceso` (1) | `rol`, `permiso`, `rol_permiso`, `usuario_permiso`, `usuario`, `sesion`, `cambio_usuario`, `enlace_recuperacion`, `contrasena_anterior` | P1 |
| `archivos` (1) | `archivo` | B2 |
| `cargas` (2) | `carga`, `carga_archivo`, `carga_alcance`, `fila_carga`, `observacion_carga` | B2 |
| `parametros` (2) | `contrato`, `vigencia_presupuestal`, `menu_dieta`, `costo`, `incremento_precio`, `impuesto`, `menu_franja`, `franja`, `horario_franja`, `regla_franja`, `periodo`, `cambio_periodo` | P2 |
| `programacion` (3) | `area`, `servicio`, `seccion`, `especialidad`, `area_servicio`, `equivalencia_texto`, `criterio_prioridad`, `cambio_prioridad`, `cama`, `paciente`, `registro_censo`, `version_programacion`, `version_carga`, `dieta_programada`, `observacion_dieta` | P3 |
| `convenios` (3) | `medico`, `servicio_medico`, `convenio`, `cupo_comida`, `fecha_especial`, `festivo`, `cambio_convenio` | P6 |
| `peticiones` (4) | `peticion_extra` | P4 |
| `consumos_medicos` (4) | `marcacion`, `comida_medico`, `cambio_comida` | P7 |
| `envios` (5) | `envio` | P5 |
| `cierre` (6) | `novedad`, `novedad_destino`, `seguimiento_novedad`, `ajuste`, `ajuste_detalle` | P9 |
| `liquidacion` (7) | `servicio_prestado`, `liquidacion`, `liquidacion_resumen` | P10 |
| `reportes` (7) | `reporte` | P11 |

---

## 4. Acceso (`acceso`, P1)

### `rol`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `codigo` | VARCHAR(30) | | UK. `nutricion`, `nutricion_lider`, `enfermeria`, `enfermeria_lider`, `contratista`, `contratista_lider`, `docencia`, `docencia_lider`, `hoteleria`, `hoteleria_lider`, `admin_ti` |
| `nombre` | VARCHAR(60) | | Ej.: Hotelería · líder |
| `rol_base_id` | INT | N | FK `rol`. En un líder, su rol general; vacío en los generales y en `admin_ti` |
| `es_lider` | BOOLEAN | | |
| `descripcion` | VARCHAR(255) | | |
| `alcance` | VARCHAR(120) | | Ej.: Todo el contrato; Todos los pacientes |
| `pantalla_inicio` | VARCHAR(80) | | Ruta del inicio |

Los roles se cargan con las semillas y no se editan en el MVP.

### `permiso`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `codigo` | VARCHAR(60) | | UK. Lo que revisa el código. Ej.: `ajustes.registrar` |
| `accion` | VARCHAR(120) | | Texto de la pantalla Roles y permisos |
| `reservado_lider` | BOOLEAN | | Verdadero si solo lo tienen los líderes |
| `otorgable` | BOOLEAN | | Verdadero si se otorga por usuario en vez de venir con el rol (`dietas.cancelar`) |
| `rol_base_permitido` | VARCHAR(30) | N | Rol general al que se puede otorgar (ej.: `nutricion`) |

### `rol_permiso`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `rol_id` | INT | | PK, FK `rol` |
| `permiso_id` | INT | | PK, FK `permiso` |
| `alcance` | VARCHAR(120) | N | Texto para la pantalla. Ej.: Solo lo publicado |

Un líder tiene en `rol_permiso` los permisos de su rol general más los reservados (se cargan con las semillas).

### `usuario_permiso`

Permisos que no vienen con el rol y se otorgan a una persona. En el MVP solo `dietas.cancelar` (`permiso.otorgable = true`), y solo para usuarios de Nutrición (`rol_base_permitido = nutricion`). Lo otorga quien crea el usuario (Administración TI o el líder de Nutrición); después solo Administración TI lo quita o lo da.

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `usuario_id` | INT | | PK, FK `usuario` |
| `permiso_id` | INT | | PK, FK `permiso` (con `otorgable = true`) |
| `otorgado_por` | INT | | FK `usuario` |
| `otorgado_en` | DATETIME(6) | | |

Los permisos de un usuario son los de su rol más los suyos; `exigir_permiso` revisa los dos. Otorgar o quitar queda en `cambio_usuario` (acción `cambio_de_permisos`).

### `usuario`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `usuario` | VARCHAR(40) | | UK. Ej.: `jrios.ext` |
| `nombre_completo` | VARCHAR(120) | | |
| `documento` | VARCHAR(20) | | UK. Sin puntos |
| `correo` | VARCHAR(120) | | |
| `telefono` | VARCHAR(20) | N | |
| `cargo` | VARCHAR(80) | N | |
| `rol_id` | INT | | FK `rol` |
| `dependencia` | VARCHAR(80) | N | Ej.: Alimentación; Enfermería piso 4 (solo informativo, no limita lo que ve) |
| `estado` | VARCHAR(20) | | CK `activo`, `desactivado` |
| `acceso_desde` | DATE | | |
| `acceso_hasta` | DATE | N | |
| `contrasena_hash` | VARCHAR(255) | | Argon2id |
| `contrasena_cambiada_en` | DATETIME(6) | | |
| `debe_cambiar_contrasena` | BOOLEAN | | Tras una contraseña temporal |
| `ultimo_ingreso` | DATETIME(6) | N | |
| `creado_por` | INT | N | FK `usuario`. Admin o el líder del rol |
| `creado_en` | DATETIME(6) | | |
| `version` | INT | | |

Índices: `(rol_id, estado)`, `(ultimo_ingreso)`, `(correo)`.

### `sesion`

Técnica: se depura al vencer.

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | BIGINT | | PK |
| `token_hash` | BINARY(32) | | UK. SHA-256 de la cookie |
| `csrf_hash` | BINARY(32) | | |
| `usuario_id` | INT | | FK `usuario` |
| `creada_en` | DATETIME(6) | | |
| `ultima_actividad_en` | DATETIME(6) | | Vence tras la inactividad configurada (10 min por defecto) |
| `vence_en` | DATETIME(6) | | Máximo 12 h |
| `ip` | VARCHAR(45) | | |

### `cambio_usuario`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `usuario_id` | INT | | FK `usuario`. Cuenta afectada |
| `en` | DATETIME(6) | | |
| `accion` | VARCHAR(30) | | CK `creacion`, `edicion`, `cambio_de_rol`, `cambio_de_permisos`, `desactivacion`, `reactivacion`, `restablecimiento` |
| `detalle` | JSON | | Antes y después |
| `motivo` | VARCHAR(255) | | Obligatorio |
| `realizado_por` | INT | | FK `usuario` |

Índice: `(en)` para consultas paginadas de historial por rango de fechas (`GET /usuarios/cambios`).

### `enlace_recuperacion` y `contrasena_anterior`

| Tabla | Columnas |
|---|---|
| `enlace_recuperacion` | `id`, `usuario_id` (FK), `token_hash` BINARY(32) UK, `creado_en`, `vence_en` (30 min), `usado_en` N |
| `contrasena_anterior` | `id`, `usuario_id` (FK), `contrasena_hash`, `usada_hasta` (se consultan las últimas 5; no se borran filas) |

---

## 5. Archivos y cargas (`archivos` y `cargas`, B2)

### `archivo`

Archivos guardados en MinIO: los datos de las cargas y las exportaciones generadas en segundo plano. No hay archivos de soporte.

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | BIGINT | | PK |
| `nombre_original` | VARCHAR(200) | | |
| `clase` | VARCHAR(20) | | CK `carga`, `exportacion` |
| `tipo_mime` | VARCHAR(100) | | Revisado por el contenido |
| `tamano_bytes` | BIGINT | | |
| `sha256` | BINARY(32) | | Nombre del objeto en MinIO |
| `filas` | INT | N | |
| `subido_por` | INT | | FK `usuario` |
| `subido_en` | DATETIME(6) | | |
| `expira_en` | DATETIME(6) | N | Solo exportaciones (se depuran a los 7 días) |

### `carga`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `tipo` | VARCHAR(30) | | CK `dinamica_hospitalizacion`, `dinamica_urgencias`, `censo_hospitalizacion`, `censo_urgencias`, `convenios`, `biometrico`, `contingencia` |
| `generado_en` | DATETIME(6) | N | Censos: fecha y hora de generación que trae el encabezado del archivo |
| `subtipo` | VARCHAR(10) | N | Contingencia: `pc01` (dietas), `pc02` (envíos), `pc03` (comidas de médicos) |
| `cargada_por` | INT | | FK `usuario` |
| `cargada_en` | DATETIME(6) | | |
| `periodo_id` | INT | N | FK `periodo` |
| `fecha_servicio` | DATE | N | Listas, censo y contingencia |
| `franja_id` | INT | N | FK `franja`. Listas y contingencia |
| `tardia` | BOOLEAN | | Verdadera si se carga con el periodo en revisión |
| `motivo` | VARCHAR(255) | N | Contingencia y cargas tardías |
| `campos` | JSON | N | Campos del formulario que `aplicar` necesita (`mes`, `modo`, `subtipo`…), tal como se validaron al subir. Migración `b2c4a1d9e7f0` |
| `filas_leidas` | INT | | |
| `filas_validas` | INT | | |
| `filas_con_error` | INT | | |
| `filas_novedad` | INT | | |
| `estado` | VARCHAR(20) | | CK `validando`, `rechazada`, `por_corregir`, `lista`, `aplicando`, `incluida`, `publicada`, `descartada` |
| `mensaje_rechazo` | VARCHAR(255) | N | |
| `descartada_por` | INT | N | FK `usuario` |
| `descartada_en` | DATETIME(6) | N | |
| `version` | INT | | |

Índices: `(tipo, cargada_en)`, `(fecha_servicio, franja_id, estado)`, `(periodo_id, estado)`.

### `carga_archivo` y `carga_alcance`

| Tabla | Columnas | Para qué |
|---|---|---|
| `carga_archivo` | `carga_id` PK FK, `archivo_id` PK FK | Archivos de la carga |
| `carga_alcance` | `carga_id` PK FK, `seccion_id` PK FK | Secciones que trae la carga, leídas de los títulos del archivo |

### `fila_carga`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | BIGINT | | PK |
| `carga_id` | INT | | FK `carga` |
| `numero_fila` | INT | | UK con `carga_id` |
| `datos_originales` | JSON | | La fila como venía, **solo con las columnas que usa el lector** (en el censo se descartan CAT, GRAD, FUERZA, DIAS, COD DIAG y DIAGNOSTICO) |
| `seccion_id` | INT | N | FK `seccion` (del título que la antecede) |
| `paciente_id` | BIGINT | N | FK `paciente` |
| `cama_id` | INT | N | FK `cama` |
| `medico_id` | INT | N | FK `medico` |
| `fecha` | DATE | N | |
| `franja_id` | INT | N | FK `franja` |
| `menu_dieta_id` | INT | N | FK `menu_dieta` |
| `cantidad` | INT | N | |
| `resultado` | VARCHAR(20) | N | Convenios: CK `nuevo`, `modificado`, `terminado`, `sin_cambios` |
| `estado` | VARCHAR(20) | | CK `valida`, `con_error`, `novedad`, `corregida`, `incluida`, `descartada` |

Índice: `(carga_id, estado, id)`.

### `observacion_carga`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | BIGINT | | PK |
| `fila_carga_id` | BIGINT | | FK `fila_carga` |
| `tipo` | VARCHAR(30) | | CK `error`, `inconsistencia`, `diferencia_censo`, `dieta_no_reconocida`, `aviso_nada_via_oral`, `fuera_del_periodo`, `seccion_ya_enviada`, `ya_registrado` |
| `campo` | VARCHAR(60) | | |
| `valor_archivo` | VARCHAR(255) | N | |
| `que_corregir` | VARCHAR(255) | | |
| `sugerencia` | VARCHAR(255) | N | Ej.: el nombre de dieta más parecido del catálogo |
| `guardar_equivalencia` | BOOLEAN | | `dieta_no_reconocida`: al corregir, guarda el texto y la dieta elegida en `equivalencia_texto` |
| `correccion` | VARCHAR(255) | N | |
| `nota` | VARCHAR(255) | N | |
| `estado` | VARCHAR(20) | | CK `por_corregir`, `corregida`, `aceptada` |
| `corregida_por` | INT | N | FK `usuario`. Cualquier usuario del rol de la carga |
| `corregida_en` | DATETIME(6) | N | |

---

## 6. Parámetros del contrato y periodos (`parametros`, P2)

Todo lo de este módulo lo edita el **líder de hotelería**, salvo `regla_franja`, que edita el **líder de Nutrición** (S-27).

### `contrato`

`id`, `numero` (Ej.: 305/2025), `contratista` (Ej.: DIABEN SAS), `nombre`, `vigente_desde`, `vigente_hasta`, `valor_total` DECIMAL(16,2), `version`. Lo edita el líder de hotelería. Puede haber varios contratos (anterior, vigente y siguiente) sin vigencias traslapadas; cada periodo, ítem y costo pertenece a uno, y un contrato nuevo puede copiar del anterior el catálogo, los costos, las franjas y los impuestos.

### `vigencia_presupuestal`

`contrato_id` PK FK, `anio` PK, `valor` DECIMAL(16,2), `motivo`. Ej. del contrato 2026-2030: 2026 $906.000.000; 2027 $12.067.920.000; 2028 $13.274.712.000; 2029 $14.602.183.200; 2030 $9.369.734.220. Lo edita el líder de hotelería.

### `menu_dieta`

Catálogo de lo que se sirve y se paga.

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `contrato_id` | INT | | FK `contrato` |
| `categoria` | VARCHAR(20) | | CK `dieta`, `menu_medico`, `adicional` |
| `nombre` | VARCHAR(80) | | UK con `contrato_id` y `categoria`. Con él se reconocen las dietas y observaciones de Dinámica |
| `nombre_normalizado` | VARCHAR(80) | | Generada: minúsculas y sin tildes, para comparar con los archivos |
| `codigo` | VARCHAR(20) | N | Abreviatura del contrato (BL, BL PEQ, S/GR, S/S, NTC, LIQ CL, DIAB II…). UK con `contrato_id`. Las listas también se reconocen por ella |
| `descripcion` | VARCHAR(255) | N | |
| `cantidad_maxima` | INT | N | Adicionales: límite por petición |
| `sin_servicio` | BOOLEAN | | Dietas que no se preparan, no se envían ni se cobran (Nada vía oral). Por defecto falso |
| `disponible_desde` | DATE | | |
| `disponible_hasta` | DATE | N | Al "eliminar" |
| `motivo` | VARCHAR(255) | | |
| `version` | INT | | |

### `costo`

`id`, `menu_dieta_id` (FK), `franja_id` (FK, N: vacío para adicionales, que tienen un solo precio), `valor` DECIMAL(14,5), `vigente_desde`, `vigente_hasta` N, `motivo`, `incremento_id` N (FK `incremento_precio`), `registrado_por` (FK), `registrado_en`. Sin traslapes por ítem y franja; `vigente_desde` no puede caer en un periodo aprobado. Índice `(menu_dieta_id, franja_id, vigente_desde)`.

### `incremento_precio`

`id`, `contrato_id` FK, `porcentaje` DECIMAL(7,4), `categoria` N (vacío = todo el catálogo), `desde` DATE, `motivo` (Ej.: IPC 2027 5,1 %; Otrosí n.º 2), `registrado_por`, `registrado_en`. Crea un costo nuevo por cada ítem y franja afectados.

### `impuesto`

`id`, `concepto` CK `dieta`, `adicional`, `menu_medico`, `nombre` (Ej.: Impuesto al consumo), `porcentaje` DECIMAL(5,2), `vigente_desde`, `vigente_hasta` N, `motivo`, `registrado_por`, `registrado_en`. Lo edita el líder de hotelería; sin traslapes por concepto.

### `menu_franja`

`menu_dieta_id` PK FK, `franja_id` PK FK. En qué franjas normales se sirve o se puede pedir cada ítem. En las franjas intermedias se puede pedir cualquier adicional vigente.

### `franja`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `contrato_id` | INT | | FK `contrato` |
| `tipo` | VARCHAR(20) | | CK `normal`, `intermedia` |
| `nombre` | VARCHAR(40) | | Ej.: Almuerzo; Entre almuerzo y onces; Madrugada; Noche |
| `orden` | INT | | Orden en el día |
| `aplica_a` | VARCHAR(20) | | CK `pacientes`, `medicos`, `ambos` (las intermedias: `pacientes`) |
| `anterior_id` | INT | N | FK `franja`. Solo intermedias: franja normal anterior (vacío en Madrugada) |
| `siguiente_id` | INT | N | FK `franja`. Solo intermedias: franja normal siguiente (vacío en Noche) |
| `activa` | BOOLEAN | | |
| `version` | INT | | |

### `horario_franja`

Solo franjas normales.

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `franja_id` | INT | | FK `franja` |
| `desde` | TIME | | Inicio (apertura) |
| `hasta` | TIME | | Fin |
| `vigente_desde` | DATE | | El vigente es el de mayor `vigente_desde` ≤ fecha |
| `motivo` | VARCHAR(255) | | |
| `registrado_por` | INT | | FK `usuario` |
| `registrado_en` | DATETIME(6) | | |

Lo edita el líder de hotelería.

### `regla_franja`

Corte y ventana de dietas de cada franja normal de pacientes. Lo edita el **líder de Nutrición** (S-27). Las franjas de médicos no tienen.

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `franja_id` | INT | | FK `franja` |
| `antelacion_corte_min` | INT | | Corte: minutos antes del inicio de la franja en los que la versión pasa a definitiva. Semilla: 30 |
| `ventana_dietas_min` | INT | | Minutos después del fin en los que todavía se pide una dieta para la franja (0 = hasta el fin). Semillas: desayuno 30, almuerzo 90, comida 0 |
| `vigente_desde` | DATE | | La vigente es la de mayor `vigente_desde` ≤ fecha. UK con `franja_id` |
| `motivo` | VARCHAR(255) | | |
| `registrado_por` | INT | | FK `usuario` |
| `registrado_en` | DATETIME(6) | | |

### `periodo`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `contrato_id` | INT | | FK `contrato` |
| `nombre` | VARCHAR(40) | | Ej.: Noviembre 2026 |
| `tipo` | VARCHAR(20) | | CK `mensual`, `quincenal`, `especial` |
| `desde` | DATE | | |
| `hasta` | DATE | | |
| `observacion` | VARCHAR(255) | N | |
| `estado` | VARCHAR(20) | | CK `abierto`, `cerrando`, `en_revision`, `aprobado` |
| `cierre_forma` | VARCHAR(20) | N | CK `automatico`, `manual` |
| `cerrado_en` | DATETIME(6) | N | |
| `cerrado_por` | INT | N | FK `usuario`. Vacío si fue automático |
| `justificacion_cierre` | TEXT | N | Obligatoria si fue manual |
| `aprobado_en` | DATETIME(6) | N | |
| `aprobado_por` | INT | N | FK `usuario` (líder de hotelería) |
| `bloqueado_por_trabajo` | BIGINT | N | FK `trabajo`. Bloqueo lógico mientras está `cerrando` |
| `bloqueo_vence_en` | DATETIME(6) | N | |
| `version` | INT | | |

Sin traslapes. "Listo para aprobar" = `en_revision` sin novedades abiertas (se calcula). Índice `(desde, hasta)`.

### `cambio_periodo`

`id`, `periodo_id` (FK), `en`, `de_estado`, `a_estado`, `usuario_id` N (vacío si fue el sistema), `justificacion` N. Historial de estados del periodo.

---

## 7. Programación de dietas (`programacion`, P3)

### `area`, `servicio`, `seccion`, `cama`

| Tabla | Columnas | Notas |
|---|---|---|
| `area` | `id`, `codigo` UK (`hospitalizacion`, `urgencias`), `nombre` | Sale del tipo de censo y de lista; es la subcategoría de liquidación de las dietas |
| `servicio` | `id`, `area_id` FK, `piso` SMALLINT (UK con `area_id`), `nombre` | El piso. Se crea solo con los dígitos del código de sección. Ej.: Piso 12 |
| `seccion` | `id`, `servicio_id` FK, `codigo` VARCHAR(10) UK (ej.: `02C`, `12S`), `nombre` (como en el censo, sin espacios sobrantes), `nombre_normalizado`, `criterio_prioridad_id` N FK, `asignada_a_mano` BOOLEAN, `version` | El criterio se asigna al crearla si su nombre cumple el patrón de un criterio; el líder de Nutrición lo cambia o lo quita (`asignada_a_mano` evita que el patrón lo vuelva a poner) |
| `criterio_prioridad` | `id`, `codigo` UK, `nombre`, `tipo` CK `edad`, `seccion`, `edad_menor_que` N, `edad_desde` N, `patron_nombre` N (ej.: `UCI%`), `orden` (UK), `activo`, `version` | Lo edita el líder de Nutrición. Semillas: `ninos` (<18), `adultos_mayores` (≥60), `maternidad` (`Cuarto Sur%`), `uci` (`UCI%`), `urgencias` (`URG%`). Las edades de las semillas no se editan |
| `cambio_prioridad` | `id`, `en`, `usuario_id` FK, `detalle` JSON (antes y después), `motivo` | Historial de cambios de criterios, orden y secciones |
| `cama` | `id`, `seccion_id` FK, `codigo` VARCHAR(12) (UK con `seccion_id`) | Texto. Ej.: CIPO16, 41001, 122701 |
| `especialidad` | `id`, `nombre` (como en el censo, ej.: QX-CIRUG. PLASTICA), `nombre_normalizado` UK | Se crea sola al leer el censo; sirve para el dato del paciente y el reporte de dietas por especialidad |
| `area_servicio` | `id`, `nombre` (ej.: CUIDADOS INTENSIVOS CORONARIOS), `nombre_normalizado` UK | «Área de servicio» de las listas. Se crea sola al leer; solo para consultas y reportes (no da prioridad, S-34) |
| `equivalencia_texto` | `id`, `tipo` CK `dieta`, `derivacion`, `adicional`, `franja`, `texto_normalizado` VARCHAR(255) (UK con `tipo`), `texto_ejemplo`, `menu_dieta_id` N FK (dieta o adicional que se cobra), `franja_id` N FK (tipo `franja`), `activa`, `creada_por` FK, `creada_en`, `version` | Cómo se leen los textos libres de las listas (sección 2.3.1). La crea cualquier usuario de Nutrición al corregir una carga; el líder de Nutrición la edita o la desactiva. Semillas: nombres y códigos del catálogo, prefijos de franja (DESAYUNO, NUEVES, MEDIA MAÑANA, ALMUERZO, ONCES, CENA, COMIDA, REFRIGERIO) y las dietas vistas en las listas |

### `paciente`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | BIGINT | | PK |
| `historia_clinica` | VARCHAR(20) | | UK. Identificador estable, como texto (ej.: 1000000000). En el HOMIL el número de historia es el número de documento del paciente (supuesto S-18) |
| `nombre` | VARCHAR(120) | | Como lo trae el censo (nombre y apellido) |
| `edad` | SMALLINT | N | Última conocida (del censo) |

### `registro_censo`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | BIGINT | | PK |
| `fila_carga_id` | BIGINT | | FK `fila_carga` |
| `fecha` | DATE | | |
| `paciente_id` | BIGINT | | FK `paciente` |
| `seccion_id` | INT | | FK `seccion` |
| `cama_id` | INT | N | FK `cama` |
| `edad` | SMALLINT | N | 0 para bebés |
| `numero_ingreso` | VARCHAR(20) | | Número de ingreso al hospital (distingue reingresos del mismo paciente) |
| `fecha_ingreso` | DATETIME(6) | N | FECHA/ING (dd/mm/aaaa hh:mm) |
| `especialidad_id` | INT | N | FK `especialidad` |
| `generado_en` | DATETIME(6) | | Hora del censo (copia de la carga) |
| `evento` | VARCHAR(20) | | CK `ingreso`, `alta`, `traslado`, `sin_cambios` (frente al censo anterior de la misma área) |
| `hora_evento` | DATETIME(6) | N | |

Índices `(fecha, seccion_id)`, `(paciente_id, fecha)`, `(generado_en)`.

### `version_programacion`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `fecha` | DATE | | |
| `franja_id` | INT | | FK `franja` (normal) |
| `numero` | INT | | UK con `fecha` y `franja_id` |
| `estado` | VARCHAR(20) | | CK `borrador`, `vigente`, `definitiva`, `reemplazada`, `retirada` |
| `tardia` | BOOLEAN | | Publicada después del corte con el periodo en revisión; nace `definitiva` |
| `version_anterior_id` | INT | N | FK `version_programacion` |
| `publicada_por` | INT | N | FK `usuario` |
| `publicada_en` | DATETIME(6) | N | |
| `definitiva_en` | DATETIME(6) | N | Hora del corte |
| `retirada_por` | INT | N | FK `usuario` |
| `retirada_en` | DATETIME(6) | N | |
| `motivo_retiro` | VARCHAR(255) | N | |
| `vista_por_cocina_en` | DATETIME(6) | N | |
| `version` | INT | | |

Una sola versión `vigente` o `definitiva` por fecha y franja. Índice `(fecha, franja_id, estado)`.

### `version_carga`

`version_id` PK FK, `carga_id` PK FK. Cargas que aportaron secciones a la versión.

### `dieta_programada`

Una fila por cada registro de dieta del paciente en cada versión (normalmente uno; dos o más si la lista trae varios bloques «Fecha / Dieta» para él, S-30). La versión nueva copia las filas de las secciones que no cambian y crea las de las secciones que trae la carga.

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | BIGINT | | PK |
| `version_id` | INT | | FK `version_programacion` |
| `fecha` | DATE | | Copia de la versión |
| `franja_id` | INT | | Copia de la versión |
| `paciente_id` | BIGINT | | FK `paciente`. UK con `version_id` y `registro` |
| `registro` | SMALLINT | | 1, 2…: orden del bloque «Fecha / Dieta» del paciente en la lista |
| `dietas_reconocidas` | JSON | N | Ids de `menu_dieta` de los términos de una dieta combinada; `menu_dieta_id` es la de mayor costo en la franja |
| `servicio_id` | INT | | FK `servicio`. Copia |
| `seccion_id` | INT | | FK `seccion`. Copia |
| `cama_id` | INT | N | FK `cama` |
| `menu_dieta_id` | INT | N | FK `menu_dieta` (categoría `dieta`): la que se cobra, según `equivalencia_texto`. Vacía si `sin_dieta` |
| `dieta_texto` | VARCHAR(255) | N | Texto de la celda Dieta como viene en la lista (ej.: BLANDA / HIPOGLUCIDA O HIPOCALORICA / HIPOSODICA) |
| `sin_dieta` | BOOLEAN | | Verdadera si el paciente está en la franja solo por adicionales de sus observaciones (onces pedidas en una dieta sin onces, S-36): no se cobra dieta |
| `observaciones` | TEXT | N | Partes de las observaciones de la lista que valen para la franja (las de su tiempo de comida y las generales) |
| `restricciones` | TEXT | N | Restricciones de la lista |
| `ordenada_en` | DATETIME | N | «Fecha» de la orden en la lista |
| `area_servicio_id` | INT | N | FK `area_servicio` |
| `numero_ingreso` | VARCHAR(20) | N | Copia del censo |
| `especialidad_id` | INT | N | FK `especialidad`. Copia del censo |
| `prioridad_orden` | SMALLINT | N | Copia: orden del criterio de prioridad que aplicó al crearla; vacío si no es prioritaria |
| `criterio_prioridad_id` | INT | N | FK `criterio_prioridad` |
| `cambio` | VARCHAR(20) | | CK `ingreso`, `alta`, `cambio`, `sin_cambios` (frente a la versión anterior) |
| `dieta_anterior_id` | INT | N | FK `menu_dieta` |
| `estado` | VARCHAR(20) | | CK `programada`, `reemplazada`, `cancelada`, `enviada`, `no_elaborada`, `no_entregada` |
| `reemplazada_por_peticion_id` | BIGINT | N | FK `peticion_extra` |
| `cancelada_por` | INT | N | FK `usuario` (con el permiso `dietas.cancelar`) |
| `cancelada_en` | DATETIME(6) | N | |
| `motivo_cancelacion` | TEXT | N | Obligatorio al cancelar |
| `envio_id` | INT | N | FK `envio` |
| `marcada_por` | INT | N | FK `usuario`. Quien marcó no elaborada o no entregada |
| `marcada_en` | DATETIME(6) | N | |
| `justificacion` | TEXT | N | Obligatoria al marcar no elaborada o no entregada |
| `fila_carga_id` | BIGINT | N | FK `fila_carga` |

Las columnas copiadas (`fecha`, `franja_id`, `servicio_id`, `seccion_id`, `prioridad_orden`, `criterio_prioridad_id`) solo las escribe el servicio de `programacion` al crear la fila y nunca se editan. Índices: `(servicio_id, fecha)`, `(seccion_id, fecha, franja_id)`, `(fecha, franja_id, estado)`, `(paciente_id, fecha)`, `(envio_id)`.

### `observacion_dieta`

Adicionales del catálogo que el lector encontró en las observaciones de la lista (sección 2.3.1). Se cobran aparte.

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | BIGINT | | PK |
| `dieta_programada_id` | BIGINT | | FK `dieta_programada` |
| `menu_dieta_id` | INT | | FK `menu_dieta` (categoría `adicional`) |
| `cantidad` | INT | | 1 si el texto no dice cantidad |
| `texto_origen` | VARCHAR(255) | | Parte de la observación de donde salió (ej.: «ALMUERZO Y CENA: + PALETA DE AGUA») |
| `estado` | VARCHAR(20) | | CK `programada`, `cancelada`, `enviada`, `no_elaborada`, `no_entregada` |
| `cancelada_por_peticion_id` | BIGINT | N | FK `peticion_extra` (cambio de dieta). Si se canceló la dieta, la observación queda `cancelada` sin petición |
| `envio_id` | INT | N | FK `envio` |
| `marcada_por` | INT | N | FK `usuario` |
| `marcada_en` | DATETIME(6) | N | |
| `justificacion` | TEXT | N | |

---

## 8. Peticiones extra (`peticiones`, P4)

### `peticion_extra`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | BIGINT | | PK |
| `paciente_id` | BIGINT | | FK `paciente` |
| `servicio_id` | INT | | FK `servicio`. Área que la pide |
| `seccion_id` | INT | | FK `seccion` |
| `cama_id` | INT | N | FK `cama` |
| `menu_dieta_id` | INT | | FK `menu_dieta`. Un adicional o una dieta |
| `es_dieta` | BOOLEAN | | Verdadero si pide una dieta (dieta adicional) |
| `cantidad` | INT | | Hasta la `cantidad_maxima` del producto |
| `fecha` | DATE | | |
| `entrega_tipo` | VARCHAR(10) | | CK `ahora`, `franja`, `hora` |
| `hora_entrega` | DATETIME(6) | | Calculada: ahora, inicio de la franja elegida u hora pedida |
| `franja_id` | INT | | FK `franja` (normal o intermedia) que contiene `hora_entrega` |
| `editable_hasta` | DATETIME(6) | N | `hora_entrega` − antelación general; vacío si es "Ahora" |
| `justificacion` | TEXT | N | Obligatoria si cambia una dieta ya enviada |
| `estado` | VARCHAR(20) | | CK `registrada`, `enviada`, `cancelada`, `no_elaborada`, `no_entregada` |
| `prioridad_orden` | SMALLINT | N | Copia al registrar |
| `criterio_prioridad_id` | INT | N | FK `criterio_prioridad` |
| `registrada_por` | INT | | FK `usuario` |
| `registrada_en` | DATETIME(6) | | |
| `vista_por_cocina_en` | DATETIME(6) | N | |
| `cancelada_por` | INT | N | FK `usuario` |
| `cancelada_en` | DATETIME(6) | N | |
| `motivo_cancelacion` | VARCHAR(30) | N | CK `usuario`, `cambio_de_dieta`, `novedad` |
| `envio_id` | INT | N | FK `envio` |
| `marcada_por` | INT | N | FK `usuario` |
| `marcada_en` | DATETIME(6) | N | |
| `justificacion_marca` | TEXT | N | No elaborada o no entregada |
| `fila_carga_id` | BIGINT | N | FK `fila_carga`. Si vino de contingencia |
| `clave_unica` | VARCHAR(80) | N | Generada: `paciente·producto·fecha·franja` si no está cancelada; si no, `NULL`. **UK** |
| `clave_cambio_dieta` | VARCHAR(60) | N | Generada: `paciente·fecha·franja` si `es_dieta` y no está cancelada; si no, `NULL`. **UK** (un cambio de dieta por franja) |
| `version` | INT | | |

Índices: `(servicio_id, fecha)`, `(fecha, franja_id, estado)`, `(paciente_id, fecha, franja_id)`, `(estado, vista_por_cocina_en)`.

---

## 9. Envíos (`envios`, P5)

### `envio`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `fecha` | DATE | | |
| `franja_id` | INT | | FK `franja` |
| `servicio_id` | INT | | FK `servicio` |
| `seccion_id` | INT | N | FK `seccion`. Vacío si es dieta por dieta o una petición suelta |
| `modo` | VARCHAR(20) | | CK `seccion`, `individual` |
| `version_id` | INT | N | FK `version_programacion` (definitiva). Vacío si solo lleva peticiones |
| `origen` | VARCHAR(20) | | CK `sistema`, `contingencia` |
| `fila_carga_id` | BIGINT | N | FK `fila_carga`. Solo contingencia |
| `elementos` | INT | | Dietas, observaciones y peticiones que incluye |
| `tardio` | BOOLEAN | | Confirmado después del fin de la franja de sus elementos (o cargado por contingencia en un periodo en revisión) |
| `confirmado_por` | INT | | FK `usuario` |
| `confirmado_en` | DATETIME(6) | | |

Los elementos apuntan a su envío con `envio_id`; un elemento ya enviado no entra en otro. Índices: `(fecha, servicio_id)`, `(fecha, franja_id)`, `(seccion_id, fecha)`.

---

## 10. Convenios (`convenios`, P6)

Un convenio es **médico + mes**: cuántas comidas de cada tipo tiene en el mes (cupo de días hábiles), qué fechas de fin de semana o festivo tiene almuerzo, su tipo de menú y su especialidad. Así llegan los archivos de Docencia (sección 10.1).

| Tabla | Columnas | Notas |
|---|---|---|
| `medico` | `id`, `documento` VARCHAR(20) UK (texto), `nombre_completo` (como viene, en mayúsculas, sin espacios sobrantes) | |
| `servicio_medico` | `id`, `nombre` (ej.: ENDOCRINOLOGÍA), `nombre_normalizado` UK | Especialidad del médico («Servicio» en el Excel). Catálogo propio, distinto al de especialidades del censo; se crea solo al leer |
| `convenio` | `id`, `medico_id` FK, `mes` DATE (primer día del mes; UK con `medico_id`), `servicio_medico_id` FK N, `tipo_menu` CK `normal`, `vegetariano`, `observaciones` TEXT N, `estado` CK `vigente`, `terminado`, `version` | Uno por médico y mes. `terminado`: lo quitó Docencia (formulario del líder, o un archivo en modo reemplazar en el que ya no aparece) |
| `cupo_comida` | `convenio_id` PK FK, `franja_id` PK FK (desayuno, almuerzo, cena, refrigerio), `cantidad` SMALLINT | Comidas del mes en días hábiles. 0 = no tiene esa comida |
| `fecha_especial` | `convenio_id` PK FK, `fecha` PK, `franja_id` PK FK (almuerzo) | Sábados, domingos y festivos en que tiene la comida (las «SI» del archivo de novedades). Fuera del cupo de días hábiles |
| `festivo` | `fecha` PK, `nombre`, `activo` BOOLEAN (por defecto `TRUE`), `registrado_por`, `registrado_en` | Calendario de festivos de Colombia: viene con las semillas (los festivos oficiales de cada año) y lo mantiene el **líder de Docencia**. La fecha es inmutable y nunca se usa `DELETE` (se deshabilita con `activo = FALSE`). Define qué es día hábil para los cupos |
| `cambio_convenio` | `id`, `convenio_id` FK, `en`, `cambio` CK `creado`, `cupos`, `fechas_especiales`, `tipo_menu`, `servicio`, `observaciones`, `terminado`, `antes` JSON N, `despues` JSON N, `origen` CK `formulario`, `excel`, `fila_carga_id` N, `usuario_id`, `motivo` N (obligatorio en formulario) | Historial |

Índices: `convenio (mes, estado)`; `fecha_especial (fecha)`; `cambio_convenio (convenio_id, en)`.

Reglas:

- **Día hábil** (lunes a viernes que no es festivo): la comida cuenta contra el cupo del mes de esa franja. La que pasa el cupo queda `sobre_limite`.
- **Sábado, domingo o festivo:** la comida es `dentro` solo si la fecha está en `fecha_especial` para esa franja; si no, `fuera_de_fecha`. No cuenta contra el cupo.
- Sin convenio del mes, o con el convenio `terminado`: `sin_convenio`.
- Un médico no come dos veces la misma comida el mismo día (UK de `comida_medico`).
- El menú de la comida es el que hotelería digita del soporte físico; si no lo digita, sale del `tipo_menu` del convenio (por ejemplo, Almuerzo vegetariano). Normal y vegetariano tienen costos distintos.
- No hay tipo de convenio (residente, interno…): no viene en los archivos de Docencia.

### 10.1 Archivos de Docencia

Dos formatos .xlsx, una hoja cada uno, encabezado en las filas 1 a 3 con celdas combinadas y datos desde la fila 4:

| Archivo | Ejemplo | Columnas |
|---|---|---|
| Listado del mes | «Listado de Alimentación JUNIO 2026 (Actualizado 30052026)», unas 250 filas | No., Documento de Identidad, Nombres y Apellidos, Servicio, Tipo de Menú (Alimentación Normal o Vegetariana), Alimentación: Desayuno, Almuerzo, Cena, Refrigerio, Observaciones |
| Novedad del mes | «Novedad 1 Alimentación Marzo 2026» | Las mismas sin Servicio, más «Fechas Sábados y Domingos Turnos Diurnos»: una columna por fecha (letra del día en la fila 2, número del día en la fila 3) con «SI» en las fechas que el médico tiene almuerzo |

- Al subirlo, Docencia elige el **mes** (el sistema lo sugiere con el nombre de la hoja o del archivo) y el **modo**:
  - `novedades` (por defecto): cada fila crea o modifica el convenio de ese médico en el mes; los médicos que no vienen no cambian. Una columna que no trae el archivo (Servicio en las novedades) conserva su valor.
  - `reemplazar`: el archivo es la lista completa del mes; los convenios del mes de médicos que no vienen quedan `terminado`.
- El lector ubica columnas por el texto del encabezado (sin tildes ni espacios sobrantes: «Típo de Menú» incluido), ignora «No.», lee el documento como texto y toma cada columna de fecha por su número de día dentro del mes elegido.
- Cada fila queda `nuevo`, `modificado`, `sin_cambios`, `terminado` o con error (documento vacío, cantidad no numérica, fecha que no existe en el mes, tipo de menú desconocido).

---

## 11. Marcaciones y comidas de médicos (`consumos_medicos`, P7)

### `marcacion`

`id` BIGINT, `medico_id` FK, `marcada_en` (UK con `medico_id`), `fecha`, `franja_id` N FK, `fila_carga_id` FK. Índice `(fecha, medico_id)`.

### `comida_medico`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `medico_id` | INT | | FK `medico` |
| `fecha` | DATE | | UK con `medico_id` y `franja_id` (un menú por franja) |
| `franja_id` | INT | | FK `franja` |
| `menu_dieta_id` | INT | | FK `menu_dieta` (categoría `menu_medico`: desayuno, almuerzo, cena o refrigerio, normal o vegetariano). Si hotelería no lo digita, sale del tipo de menú del convenio |
| `menu_de_convenio` | BOOLEAN | | Verdadero si el menú se tomó del convenio |
| `origen` | VARCHAR(20) | | CK `sistema`, `contingencia` |
| `fila_carga_id` | BIGINT | N | FK `fila_carga` |
| `convenio_id` | INT | N | FK `convenio` |
| `estado_convenio` | VARCHAR(20) | | CK `dentro`, `sin_convenio`, `sobre_limite`, `fuera_de_fecha` (fin de semana o festivo sin fecha especial) |
| `marcacion_id` | BIGINT | N | FK `marcacion`, UK (`uq_comida_medico_marcacion`, relación 1-a-1; permite múltiples `NULL`) |
| `anulada` | BOOLEAN | | `FALSE` por defecto. Anulación lógica (sin `DELETE`): excluye la comida de cupos, recálculo (`CONVENIO_ACTUALIZADO`), enlace biométrico y cruce P9 |
| `liquidable` | BOOLEAN | | Generada: `estado_convenio = 'dentro' AND marcacion_id IS NOT NULL` |
| `registrada_por` | INT | | FK `usuario`. Cualquier usuario de hotelería |
| `registrada_en` | DATETIME(6) | | |
| `version` | INT | | |

Índices `(fecha, franja_id)`, `(medico_id, fecha)`.

### `cambio_comida`

`id`, `comida_medico_id` FK, `en`, `campo`, `valor_anterior`, `valor_nuevo`, `motivo`, `usuario_id` FK.

---

## 12. Cierre, novedades y ajustes (`cierre`, P9)

### `novedad`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `periodo_id` | INT | | FK `periodo` |
| `tipo` | VARCHAR(30) | | CK `muchas_peticiones`, `cambio_dieta_enviada`, `no_elaborada`, `no_entregada`, `envio_sin_confirmar`, `comida_sin_convenio`, `comida_sobre_limite`, `diferencia_biometrico` |
| `momento` | VARCHAR(20) | | CK `operativa`, `cierre` |
| `clave` | VARCHAR(120) | | UK con `periodo_id`. Evita duplicados. Ej.: `sin_envio:2026-11-08:3:12` |
| `origen` | VARCHAR(20) | | CK `pacientes`, `medicos` |
| `fecha_servicio` | DATE | | |
| `franja_id` | INT | N | FK `franja` |
| `servicio_id` | INT | N | FK `servicio` |
| `seccion_id` | INT | N | FK `seccion` |
| `paciente_id` | BIGINT | N | FK `paciente` |
| `medico_id` | INT | N | FK `medico` |
| `dieta_programada_id` | BIGINT | N | FK `dieta_programada` |
| `observacion_dieta_id` | BIGINT | N | FK `observacion_dieta` |
| `peticion_extra_id` | BIGINT | N | FK `peticion_extra` |
| `comida_medico_id` | INT | N | FK `comida_medico` |
| `que_paso` | VARCHAR(255) | | Resumen para la bandeja |
| `justificacion_origen` | TEXT | N | La que dio quien la originó (contratista, Nutrición) |
| `registros_afectados` | INT | | |
| `valor_en_juego` | DECIMAL(12,2) | | |
| `estado` | VARCHAR(30) | | CK `abierta`, `resuelta_se_paga`, `resuelta_no_se_paga`, `cerrada` (informativa, cerrada por Nutrición o Enfermería, o cerrada por el sistema al dejar de aplicar) |
| `cerrada_por_carga_id` | INT | N | FK `carga`. Carga tardía que la dejó sin efecto |
| `detectada_por_carga_id` | INT | N | FK `carga`. Carga tardía que la originó |
| `resolucion_observacion` | TEXT | N | Obligatoria al resolver |
| `resuelta_por` | INT | N | FK `usuario`. Vacío si la cerró el sistema |
| `resuelta_en` | DATETIME(6) | N | |
| `ajuste_id` | INT | N | FK `ajuste`, si la resolución cambió registros |
| `detectada_en` | DATETIME(6) | | |
| `version` | INT | | |

Las peticiones de una novedad `muchas_peticiones` se leen de `peticion_extra` por paciente, fecha y franja. Índices: `(periodo_id, estado, tipo)`, `(fecha_servicio, estado)`.

### `novedad_destino`

`novedad_id` PK FK, `rol_codigo` PK (rol general). A qué roles llega cada novedad. Se llena al crearla según la tabla de la sección 2.7.

### `seguimiento_novedad`

`id`, `novedad_id` FK, `en`, `descripcion`, `usuario_id` N.

### `ajuste` y `ajuste_detalle`

Cambio directo sobre registros de un periodo no aprobado: añadir, anular o modificar uno o varios registros. Solo el líder de hotelería. Sin soportes: solo observación.

| Tabla | Columna | Tipo | N | Descripción |
|---|---|---|---|---|
| `ajuste` | `id` | INT | | PK |
| | `periodo_id` | INT | | FK `periodo` (`abierto` o `en_revision`) |
| | `novedad_id` | INT | N | FK `novedad`, si nace de una |
| | `accion` | VARCHAR(20) | | CK `anadir`, `anular`, `modificar`, `valor` (solo valor, sin registros) |
| | `concepto` | VARCHAR(20) | N | Solo `valor`: CK `dieta`, `adicional`, `menu_medico`, `otro` |
| | `observacion` | TEXT | | Obligatoria |
| | `registros` | INT | | Cuántos registros toca |
| | `valor` | DECIMAL(16,5) | | Efecto en la liquidación (positivo o negativo) |
| | `registrado_por` | INT | | FK `usuario` (líder de hotelería) |
| | `registrado_en` | DATETIME(6) | | |
| `ajuste_detalle` | `id` | BIGINT | | PK |
| | `ajuste_id` | INT | | FK `ajuste` |
| | `tabla` | VARCHAR(40) | | Ej.: `dieta_programada`, `comida_medico`, `envio` |
| | `registro_id` | BIGINT | | |
| | `antes` | JSON | N | |
| | `despues` | JSON | N | |

Los cambios se aplican con los servicios de los módulos dueños; "anular" marca el registro y lo saca de la liquidación.

---

## 13. Liquidación y reportes (`liquidacion` y `reportes`, P10 y P11)

### `servicio_prestado`

Una fila por cada cosa servida. Se alimenta con eventos (envío confirmado, marca de no entregada resuelta, comida con marcación, ajuste) y es la base de toda liquidación y análisis.

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | BIGINT | | PK |
| `periodo_id` | INT | | FK `periodo` |
| `fecha` | DATE | | |
| `franja_id` | INT | | FK `franja` |
| `area_id` | INT | N | FK `area` |
| `servicio_id` | INT | N | FK `servicio` |
| `seccion_id` | INT | N | FK `seccion` |
| `especialidad_id` | INT | N | FK `especialidad` |
| `concepto` | VARCHAR(20) | | CK `dieta`, `adicional`, `menu_medico` |
| `subcategoria` | VARCHAR(20) | | CK `hospitalizacion`, `urgencias` (dietas); `observacion`, `producto`, `dieta_adicional` (adicionales); `comida_medico` |
| `menu_dieta_id` | INT | | FK `menu_dieta`. El producto específico |
| `solicitante` | VARCHAR(20) | | CK `dinamica`, `nutricion`, `enfermeria`, `contingencia`, `hoteleria` |
| `solicitado_por` | INT | N | FK `usuario` |
| `origen` | VARCHAR(20) | | CK `sistema`, `contingencia`, `ajuste` |
| `cantidad` | INT | | |
| `costo_id` | INT | | FK `costo`. Vigente en la fecha, para el ítem y la franja |
| `valor_unitario` | DECIMAL(14,5) | | Copia del costo |
| `valor` | DECIMAL(16,5) | | Cantidad × valor unitario, sin redondear |
| `impuesto_porcentaje` | DECIMAL(5,2) | | Vigente en la fecha para el concepto |
| `valor_impuesto` | DECIMAL(16,5) | | |
| `liquidable` | BOOLEAN | | Falso: fuera del convenio, sin marcación, no entregada que no se paga |
| `motivo_no_liquidable` | VARCHAR(30) | N | |
| `tardio` | BOOLEAN | | |
| `prioridad_orden` | SMALLINT | N | |
| `estado` | VARCHAR(20) | | CK `vigente`, `anulado` |
| `dieta_programada_id` | BIGINT | N | FK |
| `observacion_dieta_id` | BIGINT | N | FK |
| `peticion_extra_id` | BIGINT | N | FK |
| `comida_medico_id` | INT | N | FK |
| `ajuste_id` | INT | N | FK `ajuste` |
| `clave_origen` | VARCHAR(60) | | UK. Tipo e identificador del elemento de origen; evita contarlo dos veces |

CK: exactamente una referencia de origen (o `ajuste_id` si el ajuste añade). Índices: `(fecha, concepto)`, `(especialidad_id, fecha)`, `(periodo_id, liquidable)`, `(servicio_id, fecha)`, `(franja_id, fecha)`.

### `liquidacion` y `liquidacion_resumen`

Foto guardada: la final al aprobar el periodo y la última provisional del periodo actual. Las consultas por rango no se guardan: se calculan sobre `servicio_prestado`.

| Tabla | Columnas |
|---|---|
| `liquidacion` | `id`, `periodo_id` FK, `estado` CK `provisional`, `final` (UK con `periodo_id`), `calculada_en`, `subtotal`, `impuestos`, `valor_ajustes`, `total` (redondeado a pesos), `registros`, `ajustes_incluidos` |
| `liquidacion_resumen` | `id`, `liquidacion_id` FK, `dimension` CK `concepto`, `subcategoria`, `area`, `servicio`, `seccion`, `especialidad`, `franja`, `producto`, `solicitante`, `valor_dimension` (código o id), `registros`, `valor` |

### `reporte`

| Columna | Tipo | N | Descripción |
|---|---|---|---|
| `id` | INT | | PK |
| `tipo` | VARCHAR(20) | | CK `liquidacion`, `desempeno` |
| `periodo_id` | INT | N | FK `periodo`, si es de un periodo |
| `desde` | DATE | | |
| `hasta` | DATE | | |
| `datos` | JSON | | Cifras calculadas (la foto) |
| `generado_por` | INT | N | FK `usuario`. Vacío si lo generó el sistema al cerrar o aprobar |
| `generado_en` | DATETIME(6) | | |
| `vigente` | BOOLEAN | | Para el periodo actual, solo el último queda vigente |

---

## 14. Auditoría y tablas técnicas (`auditoria` y `core`, B1)

### `bitacora`

Solo inserción. `id` BIGINT, `en`, `usuario_id` N, `rol` N, `ip` N, `accion` (`crear`, `modificar`, `anular`, `publicar`, `aprobar`, `exportar`, `descargar`, `ingreso_fallido`, `permiso_negado`…), `tabla` N, `registro_id` N, `antes` JSON N, `despues` JSON N, `id_peticion` N. Índices `(tabla, registro_id)`, `(usuario_id, en)`, `(en)`.

### Tablas de `core`

| Tabla | Columnas principales | Depuración |
|---|---|---|
| `parametro_sistema` | `clave` PK, `valor`, `tipo`, `permiso_edicion`, `editado_por`, `editado_en`, `version` (control de concurrencia optimista del PATCH, D2). Claves: `sesion_inactividad_min` (10, Administración TI); `peticiones_antelacion_min` (30, valor inicial) y `muchas_peticiones_umbral` (3) (líder de Nutrición, S-27); `peticiones_plazo_entrega_min` (30, del contrato: tiempo máximo de entrega de una solicitud extra; se usa en el indicador de desempeño) y `periodo_duracion_predeterminada` (`mensual`) (líder de hotelería) | No |
| `clave_idempotencia` | `usuario_id`, `clave` (UK con usuario), `ruta` (método + ruta), `huella` (SHA-256 del cuerpo; misma clave con otro cuerpo se trata como D7), `estado_http`, `respuesta` JSON, `creada_en`. Una reserva «en curso» de más de 5 min se considera huérfana y se puede retomar | 24 h |
| `trabajo` | `tipo`, `datos` JSON, `estado`, `intentos`, `max_intentos`, `disponible_desde`, `tomado_por`, `vence_en`, `punto_control`, `avance_hechas`, `avance_total`, `resultado` JSON, `ultimo_error`, `creado_por`, `creado_en`, `terminado_en`. Índice `(estado, disponible_desde)` para «tomar» con SKIP LOCKED | 30 días |
| `evento_pendiente` | `nombre`, `datos` JSON, `estado`, `intentos`, `manejadores_hechos` JSON (manejadores que ya terminaron; un reintento corre solo los que faltan), `disponible_desde`, `tomado_por`, `vence_en`, `creado_en`, `procesado_en`. Índice `(estado, disponible_desde)` para «reclamar» | 30 días (los `fallido` se conservan) |
| `latido_trabajador` | `trabajador` PK, `ultimo_latido_en`, `version_codigo` | No |
| `tarea_programada` | `nombre` PK, `cada`, `hora` N, `proxima_en`, `ultima_en` | No |

Tareas programadas del MVP:

| Tarea | Cuándo | Qué hace |
|---|---|---|
| `marcar_versiones_definitivas` | Cada minuto | Pasa a `definitiva` la versión vigente de cada franja que llegó a su corte |
| `revisar_limites_envio` | Cada minuto | Al iniciar cada franja normal, para la franja normal anterior (y las intermedias entre ellas), crea `envio_sin_confirmar` para las secciones con dietas sin enviar ni marcar |
| `cerrar_periodos` | 00:05 diario | Cierra solo los periodos cuya última fecha ya pasó |
| `vigilar_transacciones` | Cada minuto | Revisa `innodb_trx` (alerta a 10 s, corte a 60 s) |
| `depurar_tecnicas` | 03:00 diario | Sesiones vencidas, claves de idempotencia, trabajos, eventos y exportaciones viejas |

---

## 15. Restricciones que garantizan las reglas

| Regla | Cómo |
|---|---|
| Nada se escribe en un periodo `aprobado` ni mientras está `cerrando` | Servicio de `parametros` con `FOR SHARE` sobre el periodo |
| En `en_revision` solo entran cargas de fuentes confiables con fechas del periodo, ajustes y resoluciones | Servicio de `parametros` + validación por fila (`fuera_del_periodo`) |
| Publicar solo antes del corte; envíos solo con la versión definitiva y hasta el límite de envío tardío | Servicios de `programacion` y `envios`, con bloqueo de la versión |
| Peticiones de dieta solo en franja normal, desde el corte hasta el fin de la franja más su ventana; en intermedias solo adicionales | Servicio de `peticiones` con los horarios de `parametros` |
| Una lista tardía no reemplaza secciones ya enviadas; una contingencia no repite lo ya registrado | Validación por fila (`seccion_ya_enviada`, `ya_registrado`) |
| Los datos tardíos cierran o crean novedades sin tocar las ya resueltas | Trabajo `revisar_periodo`, reiniciable (UK `novedad (periodo_id, clave)`) |
| Una versión vigente o definitiva por fecha y franja | Bloqueo al publicar |
| Un elemento en un solo envío | `envio_id` se asigna una vez, con bloqueo de la fila |
| Una petición por paciente, producto, fecha y franja | UK `peticion_extra.clave_unica` |
| Un cambio de dieta por paciente y franja | UK `peticion_extra.clave_cambio_dieta` |
| Un menú de médico por franja | UK `comida_medico (medico_id, fecha, franja_id)` |
| Una marcación por médico y hora | UK `marcacion (medico_id, marcada_en)` |
| El cruce no duplica novedades | UK `novedad (periodo_id, clave)` |
| Nada se liquida dos veces | UK `servicio_prestado.clave_origen` |
| Vigencias de costos sin traslapes; un convenio por médico y mes | Servicio dueño, con bloqueo; UK `convenio (medico_id, mes)` |
| Acciones reservadas al líder | Permisos con `reservado_lider` asignados solo a roles líder |
| Cancelar dietas solo con permiso propio | `usuario_permiso` con `dietas.cancelar`; `exigir_permiso` une rol y usuario |

---

## 16. Cambios frente al modelo del Hito 2 y lo que se reflejó en Figma

Todo lo de esta tabla quedó en Figma el 29 nov (escritorio y móvil). Falta revisarlo con el cliente.

| Cambio | Tablas | Figma |
|---|---|---|
| Roles líderes | `rol`, `permiso` | Pantallas de usuarios para líderes (solo crear usuarios de su rol); acciones reservadas solo visibles para el líder |
| Secciones y prioridad configurable | `seccion`, `criterio_prioridad`, `cambio_prioridad`, copias en dietas y peticiones | Agrupar por sección en Dietas del piso y Por despachar; marca y orden de prioridad; filtro por sección; pantalla nueva del líder de Nutrición: Prioridad (criterios en orden, secciones de cada criterio) |
| Franjas intermedias | `franja` | Selector de hora de entrega con franjas intermedias |
| Cortes, ventana de dietas, cancelación de dietas y versión definitiva | `regla_franja`, `version_programacion`, `usuario_permiso`, estado `cancelada` | Corte y ventana de dietas en una pantalla del líder de Nutrición (Reglas de franjas), fuera de Nueva y Editar franja de hotelería; casilla "Puede cancelar dietas" en Nuevo usuario (Nutrición); botón "Cancelar dieta" con motivo en el detalle de la dieta; contingencia de envíos en el menú del contratista; "provisional/definitiva" en la programación |
| Cargas parciales por sección y descarte | `carga_alcance`, `version_carga` | Secciones que trae la carga; botón Descartar carga |
| Listas de Dinámica reales | `dieta_programada` (`dieta_texto`, `observaciones`, `restricciones`, `sin_dieta`, `area_servicio_id`), `observacion_dieta.texto_origen`, `equivalencia_texto`, `menu_dieta.sin_servicio` | Mostrar con cada dieta el texto de la lista, las observaciones de la franja y las restricciones (contratista, Nutrición, Enfermería); adicionales detectados en Revisar carga; corregir «dieta no reconocida» con casilla «Recordar esta equivalencia»; pantalla nueva de Nutrición: Equivalencias de textos; marca «NVO» en Por despachar |
| Peticiones con hora de entrega, límite y dieta adicional | `peticion_extra`, `menu_dieta` | Nueva petición extra (en franjas intermedias solo adicionales); límite por producto en Dietas y menús |
| Envíos por sección o individuales; no elaborada y no entregada; tardíos | `envio`, estados en dietas, observaciones y peticiones | Confirmar envío por sección o dieta; marcar no elaborada / no entregada con justificación; marca "tardío" en Por despachar y en el historial |
| Novedades operativas y destinos | `novedad`, `novedad_destino` | Avisos de novedades para Nutrición, Enfermería, contratista y Docencia; detalle de "muchas peticiones" con cancelar o cerrar |
| Periodo mensual, cierre automático o manual, datos tardíos | `periodo`, `cambio_periodo`, `carga.tardia`, `novedad.cerrada_por_carga_id` | Cerrar a mano con justificación; cargas tardías en un periodo en revisión (ver sección 2.9 y el mapa de API, sección 12) |
| Ajustes generales sin soportes | `ajuste`, `ajuste_detalle` | Pantalla de ajuste (añadir, anular, modificar) solo del líder; quitar adjuntos |
| Precios por dieta y franja, impuestos, incrementos y presupuesto | `costo.franja_id`, `impuesto`, `incremento_precio`, `contrato`, `vigencia_presupuestal`, `ajuste` (valor) | Dietas y menús con precio por tiempo de comida y código; pantallas de impuestos, incremento de precios y contrato con vigencias; ajuste de solo valor; franjas de pacientes y de médicos con los horarios del contrato |
| Liquidación por rango y análisis | `servicio_prestado`, `liquidacion_resumen`, `reporte` | Liquidación con rango de fechas y agrupación por área, franja, concepto, producto y solicitante |
| Convenios por médico y mes, con cupos por comida y fechas especiales | `convenio`, `cupo_comida`, `fecha_especial`, `festivo`, `servicio_medico` | Convenio = médico + mes: cupos de desayuno, almuerzo, cena y refrigerio, fechas de fin de semana y festivo, tipo de menú, especialidad y observaciones; sin tipo de convenio ni vigencia; carga con mes y modo (novedades o reemplazar); refrigerio como comida de médicos; formulario solo del líder |
| Configuración | `parametro_sistema` | Antelación y umbral de peticiones en la configuración del líder de Nutrición; plazo de entrega y duración del periodo en la del líder de hotelería; inactividad en Administración TI |
| Sin verificación en dos pasos ni soportes | — | Quitar adjuntos de Resolver novedad y Dietas y menús |
| Censo real y Enfermería sin piso | `carga.tipo` (dos censos), `seccion.codigo`, `especialidad`, `registro_censo` | Cargar archivos con dos censos (hospitalización y urgencias); Enfermería sin "piso 4" fijo en la sesión: inicio y listas con filtro de piso y sección; especialidad en la ficha del paciente y en reportes |
| Ficha del paciente | Consultas sobre dietas y peticiones | Pantalla nueva para Nutrición y Enfermería: datos y historial de consumo |

---

## 17. Puntos menores que quedan abiertos

Resueltos con el cliente el 29 nov: adicionales en franjas intermedias (todos; dietas no, salvo la ventana tras la franja), prioridad configurable por el líder de Nutrición, envío tardío (después del fin de la franja) y antelación de peticiones configurable por el líder de hotelería.

Resueltos también el 29 nov: envío tardío hasta el inicio de la siguiente franja normal; cancelar dietas con un permiso que se otorga al crear el usuario; la contingencia de envíos la sube el contratista.

No quedan puntos abiertos con el cliente sobre el modelo. Cancelar dietas: hasta el corte de la franja y solo usuarios de Nutrición (29 nov). Lo que falta confirmar (archivo digital de las listas, columna «Espacio Servicio de Alimentos», quién configura el corte) está en `docs/supuestos-por-confirmar.md`.

**Mejora técnica futura (post-MVP):** evaluar agregar una columna explícita `tipo_menu` (`normal` / `vegetariano`, nullable para dietas/adicionales) en `menu_dieta` para reemplazar la detección por subcadena (`RAIZ_MENU_VEGETARIANO = "vegetarian"`) en `consumos_medicos/dominio.py` (`S-06`).
