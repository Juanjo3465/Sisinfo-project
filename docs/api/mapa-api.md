# Mapa de API del SGDA

Ubicación en el repositorio: `docs/api/mapa-api.md`. Supuestos por confirmar: `docs/supuestos-por-confirmar.md`. Versión 2.6.1 · 29 nov 2026.

Contrato entre el frontend y el backend del MVP. Parte del mapa de API del equipo, le suma lo acordado en los lineamientos técnicos (`docs/guias/lineamientos-tecnicos.md`) y sigue el modelo de datos v1.6.1 (`docs/modelo/modelo-datos.md`), que tiene las reglas del negocio completas (sección 2). FastAPI genera además la documentación OpenAPI en `/api/v1/docs` (solo en desarrollo); si este archivo y el código no coinciden, se corrige uno de los dos en el mismo pull request.

## Cambios frente a la versión 1

| Cambio | Motivo |
|---|---|
| Se quita `POST /archivos` y todo campo de soporte | El cliente no quiere soportes: las resoluciones y los ajustes llevan solo observación |
| Cargas: un archivo por carga, tipos `dinamica_hospitalizacion`, `dinamica_urgencias`, `censo`, `convenios`, `biometrico`, `contingencia`; nuevo `POST /cargas/{id}/descartar` | Cargas parciales por sección; Nutrición quita listas cargadas por error |
| Programación por fecha y franja con borrador, corte y versión `definitiva`; `vista_en` pasa a `vista_por_cocina_en` | Corte antes de la franja; envíos solo con la versión definitiva |
| Nuevos `GET /servicios`, `PATCH /secciones/{id}`, `/criterios-prioridad`, `GET /pacientes/{id}` y `GET /pacientes/{id}/consumos` | Secciones y prioridad configurable por el líder de Nutrición; ficha del paciente |
| (2.1) Ventana de dietas por franja; envío tardío = después del fin de la franja; sin `permite_entre_franjas` | Respuestas del cliente del 29 nov |
| (2.3) Formato real del censo (dos censos, .xls, código de sección, especialidad); Enfermería sin alcance por piso | Censo de muestra y respuestas del cliente del 29 nov |
| (2.2) Envíos tardíos hasta el inicio de la siguiente franja normal (sin configuración aparte); `POST /dietas-programadas/{id}/cancelar` con permiso por usuario; la contingencia de envíos la sube el contratista | Respuestas del cliente del 29 nov |
| (2.1) Flujo completo de datos tardíos en un periodo en revisión (sección 12.1) | Verificación pedida por el equipo |
| Peticiones con `entrega_tipo`, franjas intermedias, límite por producto, dieta adicional; nuevo `PATCH /peticiones-extra/{id}` | Respuestas del cliente sobre peticiones |
| Envíos por sección o individuales; nuevo `POST /marcas-entrega` (no elaborada y no entregada) | Nuevos estados de entrega |
| `GET /notificaciones` sirve a todos los roles y pasa al módulo `inicio` | Las novedades operativas llegan a Nutrición, Enfermería, contratista, Docencia y hotelería |
| Novedades operativas y de cierre con destinos; `POST /novedades/{id}/cerrar`; resolución sin `autorizado_por` | Nuevas novedades y reglas de resolución |
| Nuevo `POST /ajustes` y `POST /ajustes/previsualizar` | Ajustes generales (añadir, anular, modificar) del líder de hotelería |
| Periodo: `abierto` → `cerrando` → `en_revision` → `aprobado`; cierre automático o manual con justificación; cargas tardías | Respuestas del cliente sobre el cierre |
| Nuevo `GET /liquidacion` por rango con `agrupar_por` | Liquidación de cualquier rango y análisis |
| Reportes guardados como datos; nuevo `GET /reportes/{id}` | Respuesta del cliente sobre reportes |
| (2.6) Listas de Dinámica reales: dieta como texto con equivalencias (`/equivalencias`), observaciones por franja con adicionales detectados, restricciones, área de servicio, Nada vía oral; corte (30 min), ventana de dietas y parámetros de peticiones pasan al líder de Nutrición (`/franjas/{id}/reglas`); contratos nuevos (`POST /contratos`) | Fotos de las listas y supuestos del 29 nov |
| (2.5) Precios por ítem y franja con 5 decimales, impuestos e incrementos configurables, contrato con presupuesto por vigencia, ajuste de solo valor, reportes de hotelería, horarios del contrato como semillas | Factura de octubre y contrato 2026-2030 |
| (2.4) Convenio = médico + mes, con cupos por comida (incluido refrigerio), fechas especiales, tipo de menú y especialidad; carga con mes y modo; sin tipos ni vigencias; nuevo `/festivos` (líder de Docencia) | Archivos reales de Docencia y respuestas del cliente |
| Nuevos `GET /configuracion` y `PATCH /configuracion/{clave}` | Antelaciones, umbral de peticiones, duración del periodo e inactividad de la sesión |
| Los líderes crean usuarios de su rol | Roles líderes |

---

## 1. Convenciones generales

### 1.1 Base y formato

- Todas las rutas empiezan por `/api/v1`. En este documento se omite el prefijo.
- Cuerpos en JSON (`Content-Type: application/json`), salvo:
  - las cargas: `multipart/form-data`;
  - las exportaciones y descargas: el archivo (`.xlsx` o `.pdf`).
- Nombres de campos en `snake_case` y en español, iguales a los del modelo de datos.
- Fechas de servicio: `AAAA-MM-DD` (fecha local de Bogotá). Horas del día: `HH:MM`. Instantes: ISO 8601 en UTC (`2026-11-08T17:41:00Z`). El frontend los muestra en hora de Bogotá.
- Dinero: número decimal. Precios unitarios con hasta 5 decimales (`19716.45390`, como los trae el contrato); valores por línea sin redondear; solo el `total` de una liquidación o factura va redondeado a pesos.
- `{id}`: identificador interno numérico. Nunca nombres, documentos ni historias clínicas en la ruta ni en los parámetros de consulta (los filtros por texto usan `q`).

### 1.2 Métodos

| Método | Uso |
|---|---|
| GET | Consultar listas, detalles y reportes. No cambia nada |
| POST | Crear un registro o ejecutar una acción (publicar, retirar, descartar, aplicar, cancelar, marcar, resolver, cerrar, aprobar, terminar, desactivar) |
| PATCH | Modificar parte de un registro existente |

No se usan PUT (todas las ediciones son parciales) ni DELETE (nada se borra): los usuarios se desactivan, los ítems del catálogo cierran su vigencia, los convenios se terminan y los cambios sobre registros cerrados entran como ajustes.

### 1.3 Sesión y CSRF

- El ingreso crea una sesión de servidor y deja dos cookies:
  - `sgda_sesion`: `HttpOnly; Secure; SameSite=Strict`. El frontend no la lee.
  - `sgda_csrf`: legible por el frontend, ligada a la sesión.
- Toda petición que no sea GET envía el encabezado `X-CSRF-Token` con el valor de `sgda_csrf`. Sin él, 403 `csrf_invalido`.
- La sesión vence tras 10 minutos sin uso (configurable por Administración TI) y a las 12 horas como máximo. Sin sesión, 401 `sin_sesion`.
- No hay verificación en dos pasos en ningún rol.
- Públicos (sin sesión): `POST /auth/login`, `POST /auth/recuperar-contrasena`, `POST /auth/restablecer-contrasena`.

### 1.4 Roles, líderes y alcance

Códigos de rol: `nutricion`, `enfermeria` (Enfermería y Urgencias), `contratista`, `docencia`, `hoteleria`, `admin_ti`, y un rol líder por cada uno salvo `admin_ti`: `nutricion_lider`, `enfermeria_lider`, `contratista_lider`, `docencia_lider`, `hoteleria_lider`.

En las tablas de endpoints, un rol incluye a su líder; **"líder de X"** marca las acciones reservadas al líder. El backend no revisa el nombre del rol sino el permiso (`exigir_permiso(usuario, "ajustes.registrar")`); los permisos reservados solo están asignados a los roles líder. Una acción reservada pedida por un usuario que no es líder responde 403 `sin_permiso`.

Criterio: lo que viene de una **fuente confiable** (listas y censo de Dinámica, biométrico, Excel de convenios, formato de contingencia) o de la **operación propia del rol** lo hace cualquier usuario del rol; lo que se **agrega o modifica directamente** en el sistema, solo el líder. Las peticiones extra quedan fuera del criterio.

| Rol | Cualquier usuario del rol | Solo el líder del rol |
|---|---|---|
| Nutrición clínica | Cargar listas de Dinámica y censo (también tardías, con el periodo en revisión); corregir inconsistencias de una carga y aceptar sugerencias (y guardar la equivalencia de un texto al corregirlo); descartar una carga antes de publicar; publicar y retirar versiones antes del corte; cancelar dietas (solo usuarios con el permiso `dietas.cancelar`, otorgado al crearlos); peticiones extra; cerrar novedades de "muchas peticiones"; consultas | Criterios de prioridad, su orden y las secciones de cada uno; corte y ventana de dietas de cada franja; antelación y umbral de las peticiones extra; editar o desactivar equivalencias de textos; crear usuarios de Nutrición |
| Enfermería y Urgencias | Peticiones extra de todos los pacientes (registrar, modificar, cancelar); cerrar novedades de "muchas peticiones"; consultas | Crear usuarios de Enfermería y Urgencias |
| Contratista | Confirmar envíos; subir la contingencia de envíos (PC-02), también tardía; marcar no elaborada o no entregada con justificación; consultas | Crear usuarios del contratista |
| Docencia | Cargar el Excel de convenios (añadir, modificar o terminar), también con el periodo en revisión; consultas | Crear, editar o terminar un convenio por formulario; mantener el calendario de festivos; crear usuarios de Docencia |
| Hotelería | Cargar el biométrico y los formatos de contingencia de dietas (PC-01) y de comidas de médicos (PC-03) (también tardíos; se registra quién los sube); digitar y editar comidas de médicos; consultas y exportaciones | Parámetros del contrato (contratos y presupuesto, catálogo, costos, impuestos, incrementos, franjas y sus horarios, periodos, plazo de entrega de solicitudes extra y duración del periodo); cerrar el periodo a mano; resolver novedades; ajustes; aprobar el cierre; crear usuarios de hotelería |
| Administración TI | Usuarios y roles; único que crea líderes y que edita, desactiva o restablece cuentas; tiempo de inactividad de la sesión | — |

Además del rol, el backend aplica el **alcance**:

- `enfermeria` y `nutricion` no están atadas a un piso ni a una sección: ven y piden para todos los pacientes (decisión del cliente, 29 nov). Los filtros de piso y sección son solo de consulta.
- `contratista` solo ve versiones publicadas (vigentes o definitivas) y peticiones no canceladas.
- Las novedades solo las ve el rol al que llegan.
- Un registro fuera del alcance responde 404 (no se revela que existe).

### 1.5 Listas: filtros y paginación

- Cada lista acepta solo los filtros que se indican. Un filtro desconocido responde 400 `filtro_no_permitido`.
- Filtros comunes:

| Parámetro | Regla |
|---|---|
| `desde`, `hasta` | Rango de fechas de servicio. En listas de registros diarios es obligatorio, de máximo 93 días; si no llega, el servidor usa los últimos 15 días. Las consultas agrupadas de liquidación y reportes admiten hasta 366 días |
| `q` | Texto de búsqueda, máximo 60 caracteres. Busca solo en las columnas que indica cada lista; un número busca coincidencia exacta (cama, documento, historia clínica), un texto busca por prefijo (nombre) |
| `pagina` | Desde 1. Por defecto 1 |
| `tamano` | Por defecto 50, máximo 200 |

- Respuesta de una lista:

```json
{ "elementos": [ … ], "total": 128, "pagina": 1, "tamano": 50 }
```

- Orden por defecto: lo más reciente primero, con desempate por `id`.

### 1.6 Concurrencia

- **Ediciones (PATCH):** el cuerpo incluye la `version` que el usuario vio. Si otra persona guardó antes, 409 `cambio_concurrente` y el frontend recarga. La respuesta trae la nueva `version`.
- **Idempotencia (POST):** todo POST, salvo los de `/auth`, lleva `Idempotency-Key` (un UUID que el frontend genera al abrir el formulario o el diálogo y reutiliza si reintenta). Si falta en una acción, 400 `datos_invalidos` con `campos: {"Idempotency-Key": "…"}`. Si llega repetida del mismo usuario, el servidor devuelve la misma respuesta y el mismo código de la primera vez, sin repetir la acción. La clave vale 24 horas. Casos límite (D7): si la misma clave llega con **otra ruta**, 400 `datos_invalidos` («Esta clave ya se usó en otra acción»); si la primera **sigue en curso**, 409 `tarea_en_curso`.
- **Cambios de estado** (publicar, retirar, descartar, aplicar, confirmar envío, marcar, cerrar, resolver, aprobar): el servidor bloquea el registro, vuelve a comprobar el estado y responde 409 con un mensaje que dice quién hizo qué y cuándo si la acción ya no aplica.
- **Acciones con efectos sobre otros registros** (una petición que cambia la dieta y cancela otras peticiones): si el cuerpo no trae `confirmar: true`, responde 409 `requiere_confirmacion` con la lista de efectos para que el frontend la muestre en el diálogo; con `confirmar: true`, se ejecuta.

### 1.7 Tareas en segundo plano

Las tareas pesadas responden **202 Accepted**:

```json
{
  "trabajo": { "id": 812, "tipo": "validar_carga", "estado": "pendiente" },
  "recurso": "/api/v1/cargas/77"
}
```

- El frontend consulta `recurso` (o `GET /trabajos/{id}`) cada 2 a 3 segundos hasta que el estado deja de ser `pendiente` o `en_proceso`, y muestra el avance ("Revisando 1.486 filas…").
- Mientras corre, las acciones incompatibles responden 409 `tarea_en_curso`.

### 1.8 Exportaciones

- `…/exportar?formato=xlsx|pdf`, con los mismos filtros de la consulta.
- Hasta 5.000 filas: 200 con el archivo (`Content-Disposition: attachment`).
- Más filas, o la liquidación en PDF: 202 con un trabajo; al terminar, `GET /trabajos/{id}` trae el `archivo_id` para descargarlo con `GET /archivos/{id}`. Las exportaciones se depuran a los 7 días.
- El umbral de 5.000 filas es un parámetro con nombre (`reportes.exportacion.UMBRAL_EXPORTACION_SYNC`). El PDF de las listas y reportes de P11 (incluido «Descargar lista» de Por despachar) es siempre síncrono: `archivos` solo guarda xls, xlsx y csv, así que un PDF de más filas que el umbral responde 400 `datos_invalidos` (campo `formato`) y sugiere xlsx. *Pendiente*: la liquidación en PDF (202, P10) necesita que `archivos` acepte PDF.
- Los textos escritos por usuarios se exportan como texto, nunca como fórmula.
- Cada exportación queda en la bitácora.

### 1.9 Errores

Formato único:

```json
{
  "error": {
    "codigo": "periodo_aprobado",
    "mensaje": "El periodo Noviembre 2026 ya fue aprobado por M. Ortega el 2 dic a las 15:10. Ya no se puede modificar.",
    "campos": {}
  }
}
```

| HTTP | Códigos | Cuándo |
|---|---|---|
| 400 | `datos_invalidos`, `filtro_no_permitido`, `rango_invalido` | Datos que no pasan la validación. `campos` trae el error de cada campo: `{"cantidad": "Máximo 2 por petición"}`, `{"justificacion": "Obligatoria: la dieta de la lista ya se envió"}` |
| 401 | `sin_sesion`, `credenciales_invalidas` | Sin sesión, sesión vencida o ingreso fallido |
| 403 | `sin_permiso`, `csrf_invalido`, `cuenta_desactivada` | El rol no puede hacer la operación o no es el líder |
| 404 | `no_encontrado` | No existe o está fuera del alcance del usuario |
| 409 | Ver la tabla siguiente | Choca con el estado actual |
| 413 | `archivo_muy_grande` | Más de 20 MB |
| 415 | `tipo_no_admitido` | El contenido del archivo no es xls (Excel 97-2003), xlsx o csv |
| 429 | `demasiados_intentos` | Límite de intentos de ingreso o de recuperación |
| 503 | `sistema_ocupado`, `servicio_no_disponible` | Infraestructura (no es un bug; el usuario reintenta). `sistema_ocupado`: un bloqueo esperó demasiado (`innodb_lock_wait_timeout`) o un deadlock falló también en el reintento. `servicio_no_disponible`: la base de datos o MinIO no responden |

| Código 409 | Cuándo |
|---|---|
| `periodo_aprobado` | Escritura con fecha en un periodo aprobado |
| `periodo_en_revision` | Escritura que no es carga de fuente confiable, ajuste ni resolución, con fecha en un periodo en revisión |
| `tarea_en_curso` | Hay una tarea que lo bloquea (carga aplicándose, periodo cerrándose) |
| `corte_pasado` | Publicar, retirar o descartar después del corte de la franja |
| `antes_del_corte` | Confirmar el envío de dietas antes del corte (la versión aún no es definitiva), o pedir una dieta antes del corte |
| `envio_vencido` | Confirmar un envío después del límite de envío tardío de la franja |
| `fuera_de_ventana` | Pedir una dieta después del fin de la franja más su ventana de dietas |
| `version_no_vigente` | La versión fue reemplazada o retirada |
| `edicion_vencida` | Modificar o cancelar una petición después de su `editable_hasta`, o una petición "Ahora"; cancelar una dieta después del corte de su franja |
| `ya_enviado` | El elemento ya está en un envío (o ya se marcó) |
| `ya_existe` | Rompe una regla de unicidad (petición del mismo producto en la franja, comida del médico en la franja, dos convenios del mismo médico y mes, periodo traslapado) |
| `cambio_dieta_repetido` | Ya hay un cambio de dieta para ese paciente en esa franja |
| `requiere_confirmacion` | La acción tiene efectos sobre otros registros (ver 1.6) |
| `observaciones_abiertas` | La carga tiene observaciones por corregir |
| `novedades_abiertas` | Aprobar con novedades abiertas |
| `cambio_concurrente` | Otra persona guardó antes (PATCH) |
| `contrasena_reutilizada`, `enlace_vencido` | Contraseñas |
| `operacion_no_permitida` | Autodesactivación, autocambio de rol o intento de editar/desactivar/restablecer al usuario técnico `sistema` |

Regla de los mensajes: dicen qué pasó, quién y cuándo si aplica, y qué puede hacer el usuario, con las palabras del glosario. Nunca códigos internos ni trazas.

> Agregar o cambiar un código de error es un **cambio de contrato**: lo decide quien supervisa (igual que la decisión D7), no un paquete por su cuenta. Los códigos y su formato viven aquí y como constantes en `core.errores` (clase `Codigos`).

### 1.10 Periodo de cada escritura

Toda escritura con fecha de servicio comprueba el estado de su periodo (con bloqueo compartido):

| Estado | Qué se admite |
|---|---|
| `abierto` | Todo lo que permita cada endpoint |
| `cerrando` | Nada (409 `tarea_en_curso`) |
| `en_revision` | Cargas de fuentes confiables con fechas del periodo (quedan `tardia`), resolución de novedades, ajustes y aprobación. Lo demás, 409 `periodo_en_revision` |
| `aprobado` | Nada (409 `periodo_aprobado`) |

### 1.11 Bitácora

Toda escritura queda en la bitácora con usuario, rol, fecha, IP, acción, tabla, registro y valores antes y después de los campos cambiados. También los ingresos fallidos, los 403, las exportaciones y las descargas. No hay endpoint de consulta en el MVP.

---

## 2. Servicio, tareas y configuración (módulo `core`)

| Método | Ruta | Roles | Qué hace | Vista |
|---|---|---|---|---|
| GET | `/salud` | Solo red interna (Nginx lo restringe) | Estado «listo»: base de datos, MinIO, último latido del trabajador, trabajos pendientes, antigüedad del más viejo y trabajos fallidos. 200 si todo está bien, 503 si algo falla. Solo códigos y conteos (sin texto de excepciones ni versiones). `GET /salud/vivo` es el nivel simple (el proceso responde) que usa el healthcheck de Docker | — |
| GET | `/trabajos/{id}` | Quien lanzó el trabajo | Estado de una tarea: `pendiente`, `en_proceso`, `terminado`, `fallido`; `avance` (`{"hechas": 600, "total": 1486}`), `resultado` (por ejemplo `archivo_id`) y mensaje si falló | Indicador de avance |
| GET | `/configuracion` | `hoteleria`, `nutricion`, `admin_ti` | Parámetros del sistema que el usuario puede ver (solo los de su familia de rol; un rol sin permiso no ve ni su existencia), con valor, `version`, quién y cuándo se cambió, y `puede_editar` | Parámetros (hotelería), Configuración (Administración TI) |
| PATCH | `/configuracion/{clave}` | Líder de hotelería, líder de Nutrición o `admin_ti`, según la clave | Cambia un parámetro sembrado (clave desconocida → 404): `valor`, `motivo` (obligatorio, va a la bitácora) y `version` (D2; vieja → 409 `cambio_concurrente`). Valida por clave (rango/opciones) | Ídem |

Claves:

| Clave | Por defecto | Edita |
|---|---|---|
| `sesion_inactividad_min` | 10 | `admin_ti` |
| `peticiones_antelacion_min` | 30 (valor inicial) | Líder de Nutrición (S-27) |
| `muchas_peticiones_umbral` | 3 | Líder de Nutrición (S-27) |
| `peticiones_plazo_entrega_min` | 30 (contrato) | Líder de hotelería |
| `periodo_duracion_predeterminada` | `mensual` | Líder de hotelería |

Las edades de prioridad (menos de 18 y 60 o más) son fijas y no se configuran.

---

## 3. Sesión y cuenta (módulo `acceso`, paquete P1)

| Método | Ruta | Roles | Qué hace | Vista |
|---|---|---|---|---|
| POST | `/auth/login` | Público | Inicia sesión con usuario y contraseña | Ingreso |
| POST | `/auth/logout` | Todos | Cierra la sesión en el servidor y borra las cookies | Encabezado |
| POST | `/auth/recuperar-contrasena` | Público | Crea un enlace de recuperación de 30 minutos y lo envía por correo (en segundo plano) | Recuperar contraseña, Revisa tu correo |
| POST | `/auth/restablecer-contrasena` | Público, con el enlace | Guarda la contraseña nueva y deja el enlace como usado | Crear nueva contraseña, Enlace vencido |
| GET | `/auth/me` | Todos | Usuario conectado, rol, si es líder, servicio y permisos. Con esto el frontend arma el menú y muestra u oculta las acciones reservadas | Todas |
| GET | `/cuenta` | Todos | Información personal y datos de acceso del usuario conectado | Mi cuenta |
| PATCH | `/cuenta` | Todos | Edita la información personal | Editar información personal |
| PATCH | `/cuenta/contrasena` | Todos | Cambia la contraseña pidiendo la actual | Cambiar contraseña |

### Reglas

- **Ingreso:**
  - Usuario o contraseña incorrectos responden siempre el mismo 401 `credenciales_invalidas` ("Usuario o contraseña incorrectos"), sin decir cuál falló.
  - 10 intentos fallidos por minuto desde una IP responden 429.
  - Una cuenta desactivada o fuera de su vigencia de acceso responde 403 `cuenta_desactivada`.
  - Al ingresar se crea una sesión nueva (cambia el identificador).
  - Si `debe_cambiar_contrasena`, la respuesta lo indica y el frontend lleva a Cambiar contraseña antes de cualquier otra pantalla.
- **Recuperar contraseña:** responde siempre 202 con el mismo mensaje, exista o no la cuenta ("Si la cuenta existe, enviamos un enlace al correo registrado").
- **Restablecer y cambiar contraseña:** la contraseña nueva no puede ser ninguna de las últimas 5 (409 `contrasena_reutilizada`). Un enlace vencido o usado responde 409 `enlace_vencido`. Al cambiarla se cierran las demás sesiones del usuario.

### Ejemplo: `GET /auth/me`

```json
{
  "id": 14,
  "usuario": "dsuarez",
  "nombre": "Diana Suárez",
  "rol": "enfermeria_lider",
  "rol_base": "enfermeria",
  "es_lider": true,
  "permisos": ["dietas.consultar", "peticiones.registrar", "peticiones.cancelar", "novedades.cerrar_muchas_peticiones", "usuarios.crear_de_su_rol"],
  "pantalla_inicio": "/inicio",
  "debe_cambiar_contrasena": false
}
```

`debe_cambiar_contrasena` es **aditivo** (D1): también viene en la respuesta de `/auth/login`, y se repite en `/auth/me` para que el frontend sepa, en cualquier recarga, si debe llevar a Cambiar contraseña sin pedir otro endpoint. `pantalla_inicio` es la pantalla inicial del rol (menú de F1).

---

## 4. Inicio y avisos (módulo `inicio`, mecanismo de F1; contenido de cada paquete)

| Método | Ruta | Roles | Qué hace | Vista |
|---|---|---|---|---|
| GET | `/panel` | Todos | Resumen del inicio según el rol del usuario | Inicio de cada rol |
| GET | `/notificaciones?desde=&antes=&limite=` | Todos salvo `admin_ti` | Avisos nuevos para el usuario desde la marca anterior, con cursor para paginar hacia atrás | Avisos (campana), Por despachar |

### Reglas

- `inicio` no conoce los datos: recorre los proveedores que cada módulo registró para el rol y une sus bloques o avisos.
- **Panel:** cada bloque sigue el formato del componente Tarjeta indicador con su acción en línea.

| Rol | Proveedores del panel |
|---|---|
| `nutricion` | `programacion` (estado de cada franja de hoy: cargas, inconsistencias, cruce con el censo, borrador o versión, corte), `cierre` (novedades abiertas que le llegan) |
| `enfermeria` | `programacion` (versión vigente y cambios, con filtro de piso), `peticiones` (peticiones de hoy), `cierre` (novedades que le llegan) |
| `contratista` | `envios` (secciones enviadas y pendientes de la franja, envíos tardíos), `cierre` (novedades que le llegan) |
| `docencia` | `convenios` (convenios del mes, médicos con comidas sin convenio), `cierre` (novedades que le llegan) |
| `hoteleria` | `cierre` (periodo actual y su estado, novedades abiertas por tipo), `cargas` (archivos con error), `liquidacion` (liquidación provisional del periodo) |
| `admin_ti` | `acceso` (usuarios activos por rol, sin actividad en 30 días, últimos cambios) |

- **Avisos:**
  - El frontend los consulta cada 20 a 30 segundos (en Por despachar, y en el resto de pantallas para la campana) y al volver a la pestaña.
  - `desde` es la `marca` de la respuesta anterior; la respuesta trae solo lo nuevo y una `marca` nueva. Si no se envía `desde`, devuelve los avisos de las últimas **24 horas**.
  - Responde con `ETag` y `Cache-Control: no-cache`: si nada cambió, 304 sin cuerpo.
  - **Cursor (paginar hacia atrás):** la respuesta ordena los avisos del más reciente al más antiguo y devuelve a lo sumo `limite` (por defecto **50**, tope **200**; fuera de rango se acota). Si hay más, trae `siguiente` con el instante del último aviso; para la página anterior se repite la consulta con `antes=siguiente`. `antes` acota a la actividad **anterior** a ese instante; `siguiente` es `null` cuando no quedan más. El cursor es **por hito** (un aviso por cada hito ocurrido, no por petición): una petición con dos hitos a ambos lados del corte aparece en las dos páginas que le tocan, sin perderse. Es por instante (microsegundos): dos avisos con el mismo instante exacto en el borde de página podrían repetirse o saltarse (en la práctica difieren).
  - **`incompleto` (H-7):** si algún proveedor de avisos falla, la respuesta llega con los avisos que sí se pudieron armar y `incompleto: true`; el cliente advierte que la lista puede estar incompleta. El `ETag` incluye ese estado, así que el cambio completo ↔ incompleto no queda oculto por un 304.

### Ejemplo: `GET /panel`

```json
{
  "bloques": [
    {
      "id": "programacion.almuerzo_hoy",
      "titulo": "Almuerzo",
      "valor": "3",
      "detalle": "inconsistencias por corregir · corte 11:00",
      "tono": "atencion",
      "accion": {
        "texto": "Ver inconsistencias",
        "ruta": "/nutricion/programacion/inconsistencias?franja=12"
      }
    }
  ]
}
```

`tono`: `neutro`, `atencion`, `error`, `exito`. `ruta` es interna y solo lleva identificadores.

| Rol | Avisos |
|---|---|
| `contratista` | Versión publicada, versión definitiva (al corte), versión retirada, dieta cancelada, petición registrada, modificada o cancelada, novedades que le llegan |
| `nutricion`, `enfermeria`, `docencia`, `hoteleria` | Novedades nuevas que le llegan |

### Ejemplo: `GET /notificaciones?desde=2026-11-08T17:30:00Z` (contratista)

```json
{
  "marca": "2026-11-08T17:42:10Z",
  "elementos": [
    { "tipo": "version_publicada", "id": 77, "texto": "Almuerzo v4 publicada a las 12:41 · secciones DOCE NORTE y DOCE SUR (piso 12) · 4 cambios", "en": "2026-11-08T17:41:00Z" },
    { "tipo": "peticion_registrada", "id": 431, "texto": "Gelatina sin azúcar ×1 · cama 122701 · entre almuerzo y onces (14:30)", "en": "2026-11-08T17:22:00Z" },
    { "tipo": "novedad", "id": 88, "texto": "Cambio de dieta ya enviada · cama 412 · almuerzo", "en": "2026-11-08T17:25:00Z" }
  ],
  "siguiente": null,
  "incompleto": false
}
```

---

## 5. Archivos y cargas (módulos `archivos` y `cargas`, paquete B2)

| Método | Ruta | Roles | Qué hace | Vista | Tipo |
|---|---|---|---|---|---|
| POST | `/cargas` | Según el tipo (tabla siguiente) | Sube el archivo de una carga y lanza su validación | Cargar documentos, Cargar Excel de convenios, Cargar reporte del biométrico, Cargar formato de contingencia | 202 |
| GET | `/cargas/{id}` | El rol del tipo; `hoteleria` lee todas | Estado y resultado: filas leídas, válidas, con error y con novedad, secciones que trae y resumen propio del tipo | Revisar carga, Resultado de validación | 200 |
| GET | `/cargas/{id}/observaciones` | El rol del tipo | Errores, inconsistencias, diferencias con el censo y filas fuera del periodo, por fila y campo, con la sugerencia. Filtros: `tipo`, `estado`, `pagina`, `tamano` | Inconsistencias, Comparación con el censo, Filas con error | 200 |
| PATCH | `/cargas/{id}/observaciones/{observacion_id}` | El rol del tipo | Corrige una observación con un valor o la acepta con nota. Guarda valor del archivo, corrección, quién y cuándo. En `dieta_no_reconocida`, `guardar_equivalencia: true` guarda el texto y la dieta elegida para las próximas cargas | Corregir fila, Corregir inconsistencia | 200 |
| POST | `/cargas/{id}/sugerencias` | El rol del tipo | Acepta todas las sugerencias pendientes de la carga | Diálogo Aceptar sugerencias | 200 |
| POST | `/cargas/{id}/descartar` | `nutricion` | Descarta una carga de Dinámica o censo antes de publicar: sale del borrador y queda `descartada` con quién y cuándo | Diálogo Descartar carga | 200 |
| POST | `/cargas/{id}/aplicar` | El rol del tipo (convenios, biométrico, contingencia) | Aplica la carga ya validada: sus filas pasan a los registros | Diálogo Aplicar carga | 202 |
| GET | `/cargas` | `nutricion`, `docencia`, `hoteleria` | Historial de cargas. Filtros: `tipo`, `estado`, `periodo_id`, `fecha_servicio`, `franja_id`, `tardia`, `desde`, `hasta`, `q` (archivo o persona; **aún no implementado**, TP-10), `pagina`, `tamano` | Historial de cargas, Archivos cargados | 200 |
| GET | `/archivos/{id}` | Quien tenga permiso sobre la carga o la exportación | Descarga el archivo tal como se subió o se generó | Documentos cargados, exportaciones | 200 |

| Tipo | Quién | Campos | Al aplicar |
|---|---|---|---|
| `dinamica_hospitalizacion`, `dinamica_urgencias` | `nutricion` | `fecha_servicio`, `franja_id` (normal) | No se aplica: entra al borrador de la fecha y franja y se publica con él |
| `censo_hospitalizacion`, `censo_urgencias` | `nutricion` | Ninguno: la fecha y hora salen del encabezado del archivo | No se aplica: actualiza pacientes, pisos, secciones, camas y especialidades, y sirve a la comparación con las listas |
| `convenios` | `docencia` | `mes`, `modo` (`novedades` o `reemplazar`) | Crea, modifica o termina convenios del mes |
| `biometrico` | `hoteleria` | — | Crea marcaciones y confirma comidas de médicos |
| `contingencia` | `pc02` (envíos): `contratista`; `pc01` (dietas) y `pc03` (comidas de médicos): `hoteleria` | `subtipo`, `fecha_servicio`, `franja_id`, `motivo` | Crea los registros con `origen = contingencia` |

### Reglas

- **`POST /cargas`:**
  - `multipart/form-data` con `tipo`, un `archivo` y los campos del tipo. Se pueden hacer varias cargas para la misma fecha y franja (por ejemplo, una por piso).
  - Máximo 20 MB y 5.000 filas. Tipo real xls (Excel 97-2003 binario, se lee con `xlrd`), xlsx o csv: se revisa el contenido, no la extensión.
  - Responde 202. La carga queda en `validando`; el trabajo la deja en `rechazada`, `por_corregir` o `lista`.
  - De la subida al resultado: 30 s o menos para 5.000 filas.
- **Censo:** el lector salta el encabezado (toma de ahí la fecha y hora de generación), ubica las columnas por el texto del encabezado (vienen repartidas en celdas combinadas), toma como sección cada fila de título con código y nombre (`02C UCI POS QUIRURGICA`; los dígitos son el piso), lee los pacientes hasta «CANTIDAD PACIENTES» y compara cada total y el total final con lo leído: si no cuadran, la carga queda `rechazada` ("El censo dice 10 pacientes en UCI POS QUIRURGICA y se leyeron 9"). Guarda cama, ingreso, historia, nombre, edad, fecha de ingreso y especialidad; CAT, GRAD, FUERZA, DIAS, COD DIAG y DIAGNOSTICO no pasan a la base. Cama, ingreso e historia se leen como texto aunque Excel los traiga como número. El archivo original queda guardado y solo Nutrición lo descarga.
- **Comparación con el censo:** cada lista se compara con el censo más reciente de su área generado antes del corte de su franja.
- **Secciones:** en las listas y el censo, cada título antes de un grupo de pacientes es una sección. La carga guarda las secciones que trae (`secciones` en `GET /cargas/{id}`); una sección nueva se crea con el tipo que se deduce de su nombre (ver sección 7).
- **Listas de Dinámica** (formato visto en fotos de la lista impresa; el archivo digital está por confirmar, S-28). El lector:
  - ignora el encabezado (logo y título) y toma como sección cada fila «TRIANGULO: 05C QUINTO CENTRAL» (se reconoce por el código);
  - lee por paciente los bloques Cama, Paciente, Área de servicio y Fecha, y la tabla Dieta, Observaciones, Restricciones; ignora «Espacio Servicio de Alimentos» (S-35);
  - identifica al paciente por la **cama** en el censo de su área que usa la franja; el nombre solo se compara como control (`diferencia_censo` si no coincide o si la cama no está en el censo; S-29);
  - si un paciente trae varios bloques «Fecha / Dieta», crea una dieta por bloque (`registro` 1, 2…), y cada una se envía y se cobra (S-30);
  - en cada celda de Dieta, lo separado por « / », renglones o espacios es una **combinación**: reconoce los nombres más largos primero (catálogo, códigos y `equivalencia_texto` de tipo `dieta` o `derivacion`) y cobra la dieta de **mayor costo** en la franja; un término desconocido da `dieta_no_reconocida` con sugerencia; Nada vía oral combinada con otra dieta da `aviso_nada_via_oral`, que no bloquea (S-31). Guarda el texto original (`dieta_texto`);
  - parte las **observaciones** por los prefijos de tiempo de comida y guarda en la dieta las partes de su franja más las generales; de ellas saca los **adicionales** del catálogo (nombre, código o equivalencia de tipo `adicional`, con cantidad si viene). Los adicionales detectados se muestran en la carga para revisión y no la bloquean; lo no reconocido queda como texto y no se cobra (S-32);
  - Nada vía oral (`sin_servicio`) no se envía ni se cobra, pero sus adicionales sí (S-33). Las onces pedidas por observación en una dieta sin onces entran con `sin_dieta` (S-36).
  - Si ya hay censo de la fecha, se cruza: paciente del censo que no está en la lista es una diferencia con el censo.
- **Estados de una carga:** `validando` → `rechazada`, o `validando` → `por_corregir` ⇄ `lista`. Después:
  - Dinámica y censo: `lista` → `publicada` (al publicar la versión que la incluye) o `descartada`.
  - Convenios, biométrico y contingencia: `lista` → `aplicando` → `incluida`.
- **Correcciones:** cualquier usuario del rol de la carga.
- **Descartar:** solo cargas de Dinámica o censo que no estén `publicada`, antes del corte de su franja (si no, 409 `corte_pasado`). Una carga tardía se descarta mientras no se publique.
- **Archivo no válido** (falta una columna, no se puede leer): la carga queda `rechazada` con el mensaje "No se pudo leer «marcaciones_nov.xlsx»: falta la columna «Documento». Descarga la plantilla del biométrico, copia tus datos en ella y vuelve a subirlo."
- **Celdas con fórmula:** se toma el valor que Excel guardó; si no hay valor guardado, error de fila: "Abre el archivo en Excel, guárdalo y vuelve a subirlo".
- **Cargas tardías:** con el periodo en `en_revision`, se admiten las de fuentes confiables. Reglas por fila y efecto en las novedades: sección 12.1.
- **`/aplicar`:** exige estado `lista` (si no, 409 `observaciones_abiertas`). Responde 202 y deja la carga en `aplicando`; mientras tanto no se puede cerrar el periodo. Al terminar, evento `carga_aplicada`. Si ya se está aplicando, 409 `tarea_en_curso`; en Dinámica y censo (no se aplican), 409 `cambio_concurrente`. Con la misma `Idempotency-Key` no se encola dos veces.
- **Alcance de lectura y operación:** quien tiene el permiso del tipo (`convenios.cargar`, `cargas.biometrico`, `cargas.contingencia_*`, `programacion.cargar`) lee y opera las cargas de ese tipo; `cargas.consultar_todas` (`hoteleria`) las lee todas. Una carga fuera del alcance responde 404; quien solo puede leerla y quiere operarla, 403.
- **`PATCH …/observaciones/{id}`:** `accion` `corregir` (pide `correccion`) o `aceptar` (pide `nota`, sin `correccion`). `fuera_del_periodo`, `seccion_ya_enviada` y `ya_registrado` solo se aceptan. `guardar_equivalencia` solo con `corregir` sobre `dieta_no_reconocida`. 400 si algo no cumple; 409 `cambio_concurrente` si la observación ya se resolvió o la carga ya no admite correcciones. Al resolver la última observación que bloquea, la carga pasa a `lista`. La respuesta trae la observación y el estado actual de la carga.
- **`POST …/sugerencias`:** acepta, en una sola transacción, las pendientes que traen sugerencia; las demás quedan como están. Responde `{aceptadas, carga}`.
- **Archivos:** se guardan en MinIO y no se modifican nunca. La descarga pasa por el backend, que revisa el permiso y la registra en la bitácora. No hay archivos de soporte.

### Ejemplo: `GET /cargas/{id}` (lista de hospitalización)

```json
{
  "id": 92,
  "tipo": "dinamica_hospitalizacion",
  "estado": "por_corregir",
  "fecha_servicio": "2026-11-08",
  "franja": { "id": 3, "nombre": "Almuerzo" },
  "archivo": { "id": 410, "nombre": "almuerzo_piso12.xlsx", "filas": 38 },
  "secciones": [
    { "id": 41, "codigo": "12S", "nombre": "DOCE SUR" },
    { "id": 42, "codigo": "12N", "nombre": "DOCE NORTE" }
  ],
  "cargada_por": { "id": 7, "nombre": "C. Pérez" },
  "cargada_en": "2026-11-08T14:05:00Z",
  "tardia": false,
  "periodo": { "id": 23, "nombre": "Noviembre 2026", "estado": "abierto" },
  "filas_leidas": 38,
  "filas_validas": 35,
  "filas_con_error": 0,
  "filas_novedad": 3,
  "resumen": { "inconsistencias": 2, "diferencias_censo": 1, "dietas_no_reconocidas": 1, "avisos_nada_via_oral": 0, "pacientes_con_varios_registros": 1, "adicionales_detectados": 6, "nada_via_oral": 2 }
}
```

---

## 6. Parámetros del contrato y periodos (módulo `parametros`, paquete P2)

Toda escritura de este módulo es del **líder de hotelería**, salvo las reglas de las franjas (corte y ventana de dietas), que son del **líder de Nutrición** (S-27).

| Método | Ruta | Roles | Qué hace | Vista |
|---|---|---|---|---|
| GET | `/menus-dietas` | Todos (lectura) | Catálogo del contrato con código (abreviatura), costo vigente por franja y franjas. Filtros: `categoria` (`dieta`, `menu_medico`, `adicional`), `franja_id`, `vigente`, `q` | Dietas y menús; selectores de otras pantallas |
| GET | `/menus-dietas/{id}` | Todos (lectura) | Detalle de un ítem del catálogo con sus franjas y costo vigente por franja (para edición sin depender de la página 1) | Editar dieta o menú |
| POST | `/menus-dietas` | Líder de hotelería | Crea un ítem con categoría, `codigo`, franjas con su costo inicial cada una (un solo costo si es adicional) y, si es adicional, `cantidad_maxima` | Nueva dieta o menú |
| PATCH | `/menus-dietas/{id}` | Líder de hotelería | Edita un ítem o lo deja de ofrecer desde una fecha (`disponible_hasta`, "Eliminar" en la pantalla), con `motivo` | Editar dieta o menú, Eliminar dieta o menú |
| GET | `/menus-dietas/{id}/costos` | `hoteleria` | Historial de costos del ítem por franja, con vigencia y motivo | Dietas y menús |
| POST | `/menus-dietas/{id}/costos` | Líder de hotelería | Registra el costo de una franja (`franja_id`; vacío en adicionales) desde una fecha, con hasta 5 decimales y motivo; el anterior queda con fecha de fin | Diálogo Cambiar costo |
| POST | `/incrementos-precio/previsualizar` | Líder de hotelería | Muestra los costos nuevos de un incremento (`porcentaje`, `categoria` opcional, `desde`) sin guardarlo | Diálogo Incremento de precios |
| POST | `/incrementos-precio` | Líder de hotelería | Aplica el incremento: crea un costo nuevo por cada ítem y franja, con el motivo (Ej.: IPC 2027; Otrosí n.º 2) | Diálogo Incremento de precios |
| GET | `/impuestos` | `hoteleria` | Impuestos por concepto con vigencia | Parámetros · Impuestos |
| POST | `/impuestos` | Líder de hotelería | Registra el porcentaje de un concepto (`dieta`, `adicional`, `menu_medico`) desde una fecha, con motivo | Parámetros · Impuestos |
| GET | `/contrato` | `hoteleria` | Contrato vigente: número, contratista, vigencia, valor total y valor por vigencia anual | Parámetros · Contrato |
| GET | `/contratos` | `hoteleria` | Contratos registrados (vigente, anteriores y siguiente) | Parámetros · Contrato |
| POST | `/contratos` | Líder de hotelería | Registra un contrato nuevo (número, contratista, vigencia, valor total y vigencias presupuestales) y, con `copiar_de`, copia del anterior el catálogo, los costos vigentes, las franjas con sus horarios y reglas, y los impuestos, desde el inicio del nuevo | Parámetros · Nuevo contrato |
| PATCH | `/contrato` | Líder de hotelería | Edita los datos del contrato y sus vigencias presupuestales, con motivo | Parámetros · Contrato |
| GET | `/franjas` | Todos | Franjas del día en orden: normales con horario vigente y corte, e intermedias con el horario calculado de sus vecinas. Filtro: `fecha` | Franjas; Línea del día; selector de hora de entrega |
| POST | `/franjas` | Líder de hotelería | Crea una franja normal; el sistema rehace las intermedias | Nueva franja |
| PATCH | `/franjas/{id}` | Líder de hotelería | Edita el nombre, a quién aplica o si está activa (solo franjas normales) | Editar franja |
| POST | `/franjas/{id}/horarios` | Líder de hotelería | Registra un horario desde una fecha: `desde`, `hasta` y `motivo` | Nueva y Editar franja |
| GET | `/franjas/{id}/reglas` | `nutricion`, `hoteleria` | Historial del corte y la ventana de dietas de la franja, con vigencia y motivo | Reglas de franjas |
| POST | `/franjas/{id}/reglas` | Líder de Nutrición | Registra desde una fecha `antelacion_corte_min` (corte) y `ventana_dietas_min` (dietas después de la franja), con `motivo`. Solo franjas normales de pacientes | Reglas de franjas |
| GET | `/periodos` | `hoteleria`; lectura de nombre, fechas y estado para `nutricion` y `docencia` | Periodos con su estado. Filtros: `estado`, `desde`, `hasta` | Periodos de liquidación; aviso de carga tardía en las cargas de Nutrición y Docencia |
| POST | `/periodos` | Líder de hotelería | Abre un periodo: `tipo` (por defecto el de la configuración), `desde`, `hasta`, `observacion` | Nuevo periodo de liquidación |

### Reglas

- Nada se borra: "eliminar" un ítem es `PATCH` con `disponible_hasta`. Lo ya servido se sigue liquidando con el costo vigente en su fecha.
- **Todo es configurable:** el líder de hotelería configura contratos, franjas, horarios, plazos, impuestos y precios; el líder de Nutrición, el corte (semilla: **30 minutos** antes del inicio), la ventana de dietas y los parámetros de las peticiones (S-27). Las semillas traen los valores del contrato 2026-2030: franjas de pacientes (desayuno 07:00–08:30, nueves 10:00–10:30, almuerzo 12:00–13:30, onces 15:00–15:30, comida 17:30–19:00, refrigerio 19:30–20:00) y de médicos (desayuno 06:00–08:30, almuerzo 12:00–14:30, comida 17:30–19:30, refrigerio 20:00–21:00); ventanas de dietas de 30, 90 y 0 minutos para desayuno, almuerzo y comida.
- Precios: uno por ítem y franja para dietas y menús de médicos; uno solo para adicionales. Hasta 5 decimales; se redondea solo el total.
- Costos y horarios nuevos requieren `desde` y `motivo` (por ejemplo, "Otrosí n.º 2"). Un `desde` dentro de un periodo aprobado responde 409 `periodo_aprobado`.
- El nombre de un ítem es único por contrato y categoría, y su código por contrato (409 `ya_existe`): con los dos se reconocen las dietas y observaciones de Dinámica.
- Las franjas intermedias no se crean ni se editan por la API: aparecen en `GET /franjas` con `tipo = intermedia`, `anterior` y `siguiente`.
- Los horarios de dos franjas normales activas no se pueden traslapar (400).
- **Contratos:** un solo contrato vigente por fecha (409 `ya_existe` si las vigencias se traslapan). Cada periodo, costo e ítem pertenece a un contrato; al empezar uno nuevo, los periodos nuevos lo toman solos. Al crear con `copiar_de`, los impuestos vigentes (tabla global sin `contrato_id`) cierran su `vigente_hasta` el día anterior al inicio del contrato nuevo antes de crear los nuevos desde esa fecha. Las `vigencia_presupuestal` son configuración del contrato sin historial (se reemplazan en `PATCH /contrato` sin años duplicados; excepción a la regla de no usar `DELETE`). `PATCH /contrato` edita el contrato vigente (o el más reciente); `PATCH /contratos/{id}` para editar un contrato `siguiente` específico no está en el MVP.
- Un periodo no puede traslaparse con otro (409 `ya_existe`).
- Estados de un periodo: `abierto` → `cerrando` → `en_revision` → `aprobado`. Los cambios de estado los hace el módulo `cierre` (sección 12).

### Ejemplo: `GET /franjas?fecha=2026-11-08` (extracto)

```json
{
  "elementos": [
    { "id": 1, "tipo": "intermedia", "nombre": "Madrugada", "desde": "00:00", "hasta": "07:00", "anterior": null, "siguiente": { "id": 2, "nombre": "Desayuno" } },
    { "id": 2, "tipo": "normal", "nombre": "Desayuno", "desde": "07:00", "hasta": "08:30", "corte": "06:30", "ventana_dietas_hasta": "09:00", "aplica_a": "pacientes" },
    { "id": 3, "tipo": "intermedia", "nombre": "Entre desayuno y nueves", "desde": "08:30", "hasta": "10:00", "anterior": { "id": 2, "nombre": "Desayuno" }, "siguiente": { "id": 4, "nombre": "Nueves" } }
  ]
}
```

---

## 7. Programación de dietas (módulo `programacion`, paquete P3)

La programación va por **fecha y franja normal**. Las cargas de Dinámica en `lista` se juntan en el **borrador** de su fecha y franja; al publicar, la versión nueva es la anterior con las secciones de esas cargas reemplazadas. Hasta el corte, Nutrición puede volver a cargar, descartar, publicar y retirar; al corte, la versión vigente pasa a **definitiva**.

| Método | Ruta | Roles | Qué hace | Vista |
|---|---|---|---|---|
| GET | `/programacion/hoy` | `nutricion` | Estado de cada franja de hoy: cargas y su estado, inconsistencias, cruce con el censo, borrador, versión vigente, corte | Inicio (Nutrición) |
| GET | `/versiones-programacion/borrador?fecha=&franja_id=` | `nutricion` | Borrador: cargas incluidas, secciones que cambian y cambios frente a la versión vigente (ingresos, altas, cambios de dieta) | Revisar y publicar |
| POST | `/versiones-programacion/{id}/publicar` | `nutricion` | Publica el borrador como versión vigente y avisa al contratista | Diálogo Publicar |
| POST | `/versiones-programacion/{id}/retirar` | `nutricion` | Retira la versión vigente, con `motivo`: vuelve a quedar vigente la anterior | Diálogo Retirar publicación |
| GET | `/versiones-programacion/{id}` | `nutricion` | Detalle: estado, cargas que aportaron, dietas por sección y cambios frente a la anterior | Versión publicada |
| GET | `/versiones-programacion` | `nutricion` | Historial de versiones. Filtros: `desde`, `hasta`, `franja_id`, `estado`, `tardia`, `pagina`, `tamano` | Historial de versiones publicadas |
| GET | `/programacion?fecha=&franja_id=&servicio_id=&seccion_id=` | `contratista`, `enfermeria`, `nutricion`, `hoteleria` | Programación vigente o definitiva agrupada por servicio y sección: dietas con prioridad, observaciones y peticiones de la franja, estado de envío (Nutrición ve si ya se envió) y cambios frente a la versión anterior. Filtros también: `prioritaria`, `con_cambios`, `con_extras` | Por despachar, Dietas del piso, Programación del día (Nutrición y hotelería) |
| GET | `/programacion/exportar?formato=pdf&fecha=&franja_id=&servicio_id=&seccion_id=` | `contratista`, `nutricion`, `hoteleria` | Lista de la franja por servicio y sección, en orden de prioridad, para llevar en el carro como guía de entrega. Permiso `programacion.descargar_lista`; solo PDF, síncrono, hasta 5.000 filas (más → 400); Hotelería la recibe sin dieta, observaciones ni restricciones (CL-08). Implementado en `reportes` (P11) | Por despachar |
| POST | `/versiones-programacion/{id}/vista` | `contratista` | Marca que la cocina vio la versión (`vista_por_cocina_en`) | Por despachar |
| GET | `/dietas-programadas` | `nutricion`, `enfermeria`, `hoteleria` | Consulta de dietas. Filtros: `desde`, `hasta`, `franja_id`, `servicio_id`, `seccion_id`, `estado`, `prioritaria` (sí o no), `criterio_prioridad_id`, `q` (cama, paciente, historia clínica o dieta), `pagina`, `tamano` | Historial de dietas, Datos del periodo · Programación |
| POST | `/dietas-programadas/{id}/cancelar` | Usuarios de Nutrición con el permiso `dietas.cancelar` | Cancela una dieta de la lista con `motivo`; cancela también sus observaciones | Diálogo Cancelar dieta |
| GET | `/dietas-programadas/{id}` | `nutricion`, `enfermeria`, `contratista`, `hoteleria` | Detalle de una dieta: paciente, cama, sección, área de servicio, dieta que se cobra y texto de la lista, observaciones y restricciones de la franja, adicionales, versión, cambio frente a la anterior, peticiones y envíos (hotelería no recibe los textos de observaciones ni restricciones) | Detalle de la dieta |
| GET | `/equivalencias` | `nutricion` | Equivalencias de textos de las listas. Filtros: `tipo` (`dieta`, `adicional`, `franja`), `activa`, `q` | Equivalencias de textos |
| POST | `/equivalencias` | Líder de Nutrición | Crea una equivalencia: `tipo` (`dieta`, `derivacion`, `adicional`, `franja`), `texto`, `menu_dieta_id` o `franja_id` (vacíos en `derivacion`) | Equivalencias de textos |
| PATCH | `/equivalencias/{id}` | Líder de Nutrición | Cambia el ítem o la franja, o la desactiva, con `motivo`. Vale para las cargas siguientes | Equivalencias de textos |
| GET | `/servicios` | Todos | Áreas, servicios y secciones con su tipo y prioridad | Filtros y agrupaciones |
| GET | `/criterios-prioridad` | Todos (lectura) | Criterios de prioridad en orden, con su tipo, edad o patrón de nombre y las secciones asignadas | Prioridad; leyenda de prioridad |
| POST | `/criterios-prioridad` | Líder de Nutrición | Crea un criterio de secciones (nombre, patrón opcional), con `motivo` | Prioridad |
| PATCH | `/criterios-prioridad/{id}` | Líder de Nutrición | Cambia nombre, patrón o si está activo, con `motivo` (las edades de los criterios de edad no se editan) | Prioridad |
| POST | `/criterios-prioridad/orden` | Líder de Nutrición | Guarda el orden completo: `{"ids": [1, 2, 5, 3, 4], "motivo"}` | Prioridad |
| PATCH | `/secciones/{id}` | Líder de Nutrición | Asigna la sección a un criterio de prioridad o la quita (`criterio_prioridad_id` o `null`), con `motivo` | Prioridad |
| GET | `/pacientes?q=` | `nutricion`, `enfermeria` | Busca por nombre, historia clínica o cama en el último censo de cada área. Filtros: `servicio_id` (piso), `seccion_id` | Nueva petición extra, Buscar paciente |
| GET | `/pacientes/{id}` | `nutricion`, `enfermeria` | Ficha: nombre, historia clínica, edad, prioridad, servicio, sección y cama actuales, dieta vigente de cada franja de hoy | Ficha del paciente |
| GET | `/pacientes/{id}/consumos` | `nutricion`, `enfermeria` | Historial de consumo: dietas, observaciones y peticiones con su estado de entrega. Filtros: `desde`, `hasta`, `franja_id` | Ficha del paciente · Historial |

### Reglas

- **Publicar:**
  - Solo antes del corte de la franja (409 `corte_pasado`), salvo con el periodo en `en_revision`, donde la versión nace `definitiva` y `tardia` y solo trae secciones sin envíos (sección 12.1).
  - Bloquea la versión y responde 409 `observaciones_abiertas` si alguna carga incluida tiene observaciones sin resolver ("Quedan 3 inconsistencias por corregir en almuerzo_piso12.xlsx").
  - Si otra persona publicó antes, 409 `version_no_vigente` con quién y a qué hora.
  - La versión anterior queda `reemplazada`; sus cargas, `publicada`. Evento `version_publicada`.
- **Retirar:** solo la versión vigente y antes del corte (409 `corte_pasado`). Queda `retirada` y vuelve a quedar vigente la anterior. Evento `version_retirada`.
- **Corte:** la tarea `marcar_versiones_definitivas` pasa a `definitiva` la versión vigente de cada franja al llegar su corte. Evento `version_definitiva`.
- **No hay dietas sueltas:** una dieta solo cambia con otra carga o con una petición extra que pida una dieta (sección 8).
- **Cancelar una dieta:** exige el permiso `dietas.cancelar`, que se otorga a cada usuario al crearlo (sección 15), no por rol. Solo usuarios de Nutrición pueden tenerlo. Solo hasta el corte de la franja, cuando la versión pasa a definitiva (409 `edicion_vencida`) y si la dieta no está enviada ni marcada (409 `ya_enviado`). Queda `cancelada` con quién, cuándo y `motivo`; sus observaciones también, y las peticiones del paciente siguen. Periodo: ver 1.10. Evento `dieta_cancelada` (aviso al contratista).
- **Prioridad:** el líder de Nutrición define criterios en orden (por defecto: Niños < 18, Adultos mayores ≥ 60, Maternidad, UCI, Urgencias) y qué secciones van en cada criterio de secciones; las secciones nuevas se asignan por el patrón de nombre del criterio. Cada dieta y petición guarda el criterio activo de menor orden que le aplique (`prioridad: {orden, criterio}` o `null`); las listas se ordenan por él dentro de cada sección. Los cambios valen para lo que se cree desde ese momento. Cada cambio queda en `cambio_prioridad`.
- **Alcance:** `contratista` solo ve versiones vigentes o definitivas; la respuesta trae `definitiva: true|false` y desde cuándo se puede enviar.
- **Datos del paciente:** se muestra nombre e historia clínica; no se guarda ni se devuelve el documento.
- **Datos de salud de las listas:** `dieta_texto`, `observaciones` y `restricciones` solo se devuelven a `nutricion`, `enfermeria` y `contratista`. Las exportaciones y reportes de hotelería usan solo la dieta del catálogo.
- **Nada vía oral:** aparece en Por despachar con `sin_servicio: true` ("NVO"); no se confirma ni se cobra la dieta, solo sus adicionales.

### Ejemplo: `GET /dietas-programadas/{id}` (vista del contratista)

```json
{
  "id": 5821,
  "fecha": "2026-11-08",
  "franja": { "id": 6, "nombre": "Almuerzo", "desde": "12:00", "corte": "11:30" },
  "servicio": { "id": 12, "nombre": "Piso 12" },
  "seccion": { "id": 41, "codigo": "12S", "nombre": "DOCE SUR" },
  "cama": { "id": 405, "codigo": "122701" },
  "paciente": { "id": 912, "nombre": "María Castaño", "historia_clinica": "1000000000", "edad": 67 },
  "numero_ingreso": "9000009",
  "especialidad": "MEDICINA INTERNA",
  "prioridad": { "orden": 2, "criterio": "Adultos mayores" },
  "area_servicio": "ESTANCIA GENERAL",
  "dieta": { "id": 21, "nombre": "Diabética II ó hipocalórica", "codigo": "DIAB II", "sin_servicio": false },
  "dieta_texto": "BLANDA / HIPOGLUCIDA O HIPOCALORICA / HIPOSODICA",
  "dietas_reconocidas": ["Blanda", "Diabética II ó hipocalórica", "Hiposódica"],
  "registro": 1,
  "sin_dieta": false,
  "ordenada_en": "2026-11-08T08:25:00-05:00",
  "observaciones_texto": "ALMUERZO Y CENA: DAR AREPA EN LUGAR DE PAN. ALMUERZO Y CENA: + PALETA DE AGUA",
  "restricciones": "NO PAN, NO DAR BEBIDAS (JUGO, TE O AROMÁTICAS)",
  "observaciones": [{ "id": 3310, "producto": "Paleta de agua", "cantidad": 1, "texto_origen": "ALMUERZO Y CENA: + PALETA DE AGUA", "estado": "programada" }],
  "version": { "id": 77, "numero": 4, "estado": "definitiva", "publicada_en": "2026-11-08T15:41:00Z" },
  "cambio": { "tipo": "cambio", "antes": "Blanda", "desde_version": 3 },
  "estado": "programada",
  "peticiones": [{ "id": 431, "producto": "Gelatina sin azúcar", "cantidad": 1, "franja": "Entre almuerzo y onces", "hora_entrega": "2026-11-08T19:30:00Z", "estado": "registrada" }],
  "envio": null
}
```

---

## 8. Peticiones extra (módulo `peticiones`, paquete P4)

| Método | Ruta | Roles | Qué hace | Vista |
|---|---|---|---|---|
| POST | `/peticiones-extra` | `enfermeria`, `nutricion` | Registra una petición de un adicional o de una dieta para un paciente | Nueva petición extra |
| PATCH | `/peticiones-extra/{id}` | `enfermeria`, `nutricion` | Modifica la cantidad o la hora de entrega, hasta `editable_hasta` | Editar petición |
| POST | `/peticiones-extra/{id}/cancelar` | `enfermeria`, `nutricion` | Cancela la petición; queda en el historial con quién y cuándo | Diálogo Cancelar petición |
| GET | `/peticiones-extra` | `enfermeria`, `nutricion`, `hoteleria`, `contratista` | Lista. Filtros: `desde`, `hasta`, `franja_id`, `servicio_id`, `seccion_id`, `estado`, `es_dieta`, `entrega_tipo`, `q` (cama, paciente, historia clínica o producto), `pagina`, `tamano` | Peticiones extra, Historial de peticiones, Datos del periodo · Peticiones |
| GET | `/peticiones-extra/{id}` | `enfermeria`, `nutricion`, `contratista`, `hoteleria` | Detalle con su seguimiento (registrada, modificada, vista por la cocina, enviada, cancelada o marcada) y las banderas `puede_editar` / `puede_cancelar` que el servidor calcula | Detalle de la petición |
| POST | `/peticiones-extra/{id}/vista` | `contratista` | Marca que la cocina vio la petición (`vista_por_cocina_en`) | Avisos, Por despachar |

### Reglas

- **Cuerpo de registro:** `paciente_id`, `menu_dieta_id`, `cantidad`, `entrega_tipo` y, según el tipo:
  - `ahora`: nada más; la hora de entrega es la del registro.
  - `franja`: `franja_id` (la hora de entrega es su inicio).
  - `hora`: `hora_entrega` (instante de hoy o de una fecha futura).
  - Opcionales: `justificacion`, `confirmar`.
- **Área que pide:** la sección y el piso actuales del paciente en el censo, para Nutrición y Enfermería por igual.
- **Franja:** la que contiene la hora de entrega, normal o intermedia.
  - Adicionales: en una franja normal, los ofrecidos en esa franja; en una intermedia, cualquier adicional vigente (400 con el campo).
  - Dietas: solo para una franja normal (con `entrega_tipo = franja` o una hora dentro de ella), desde su corte (409 `antes_del_corte`: antes se cambia con la lista) hasta el fin de la franja más su ventana de dietas (409 `fuera_de_ventana`: "El almuerzo admite cambios de dieta hasta las 14:30"). Una hora en una franja intermedia no admite dietas (400).
- **Límites:**
  - `cantidad` hasta la `cantidad_maxima` del producto (400 "Máximo 2 por petición").
  - Una petición por paciente, producto, fecha y franja, sin contar las canceladas (409 `ya_existe`, con quién la registró).
  - Al llegar a 3 productos distintos (umbral configurable por el líder de Nutrición, S-27) del paciente en la franja, se registra y se crea la novedad `muchas_peticiones` (la respuesta trae `novedad_creada: true`).
- **Petición de una dieta** (`menu_dieta_id` de categoría `dieta`, subcategoría "dieta adicional"):
  - Reemplaza las dietas de la lista del paciente en esa franja (todos sus registros) y cancela sus observaciones y las demás peticiones del paciente en la franja. Sin `confirmar: true` responde 409 `requiere_confirmacion` con la lista de lo que se cancela.
  - Un solo cambio de dieta por paciente y franja (409 `cambio_dieta_repetido`).
  - Si la dieta de la lista ya se envió, `justificacion` es obligatoria (400) y se crea la novedad `cambio_dieta_enviada`.
- **Modificar y cancelar:** hasta `editable_hasta` (hora de entrega menos la antelación general, que configura el líder de Nutrición). Una petición "Ahora" no se modifica, y ninguna se modifica ni cancela después de su `editable_hasta` o si ya se envió (409 `edicion_vencida` o `ya_enviado`). Cancelar la última petición de una novedad `muchas_peticiones` la cierra sola.
- **Banderas del detalle (el servidor decide, M-4/F-4):** el detalle devuelve `puede_editar` y `puede_cancelar` (booleanos), que resumen las reglas anteriores calculadas en el servidor (estado, "Ahora", `editable_hasta` y, para cancelar, `es_dieta`). La UI se guía por ellas en vez del reloj del navegador; el `PATCH`/`cancelar` igual revalida y puede responder 409 si el estado cambió entre la carga y la acción. Una **petición de dieta** sale con `puede_cancelar: false` (S-44: la dieta se cambia en la lista o pidiendo otra, no se cancela suelta), aunque `puede_editar` puede ser `true`. El detalle incluye además `ahora_servidor` (instante ISO UTC del servidor, M-8): el formulario de edición lo usa para ofrecer franjas (un adicional solo puede redirigirse a una franja que aún no empezó) sin leer el reloj del navegador.
- **Identidad del paciente (LT 11.5):** `paciente.nombre`, `paciente.historia_clinica` y `cama.codigo` solo se devuelven a quien tiene permiso de datos de salud (Nutrición, Enfermería y Contratista —este para la entrega—). Hotelería consulta la lista y el detalle, pero recibe esos tres campos en `null` (el `id` del paciente y de la cama siempre viajan). Los avisos del contratista en Inicio nunca traen identidad.
- **Periodo:** ver 1.10.
- **Estados:** `registrada` → `enviada` → (`no_entregada`); `registrada` → `no_elaborada`; `registrada` → `cancelada`. `motivo_cancelacion`: `usuario`, `cambio_de_dieta` o `novedad`.
- Eventos `peticion_registrada`, `peticion_modificada`, `peticion_cancelada`.

### Ejemplo: `POST /peticiones-extra`

Encabezados: `X-CSRF-Token`, `Idempotency-Key: 6f1d…`

```json
{ "paciente_id": 912, "menu_dieta_id": 58, "cantidad": 1, "entrega_tipo": "hora", "hora_entrega": "2026-11-08T19:30:00Z" }
```

Respuesta 201:

```json
{
  "id": 431,
  "estado": "registrada",
  "paciente": { "id": 912, "nombre": "María Castaño", "historia_clinica": "1000000000" },
  "cama": { "id": 405, "codigo": "122701" },
  "servicio": { "id": 12, "nombre": "Piso 12" },
  "seccion": { "id": 41, "codigo": "12S", "nombre": "DOCE SUR" },
  "producto": { "id": 58, "nombre": "Gelatina sin azúcar", "categoria": "adicional" },
  "es_dieta": false,
  "cantidad": 1,
  "entrega_tipo": "hora",
  "hora_entrega": "2026-11-08T19:30:00Z",
  "franja": { "id": 7, "nombre": "Entre almuerzo y onces", "tipo": "intermedia" },
  "editable_hasta": "2026-11-08T19:00:00Z",
  "prioridad": { "orden": 2, "criterio": "Adultos mayores" },
  "registrada_por": { "id": 14, "nombre": "D. Suárez" },
  "registrada_en": "2026-11-08T17:22:00Z",
  "vista_por_cocina_en": null,
  "novedad_creada": false,
  "version": 1
}
```

### Ejemplo: respuesta 409 `requiere_confirmacion` (petición de una dieta)

```json
{
  "error": {
    "codigo": "requiere_confirmacion",
    "mensaje": "Pedir Líquida clara para almuerzo reemplaza la dieta de la lista y cancela lo siguiente.",
    "campos": {},
    "efectos": {
      "dietas_reemplazadas": [
        { "id": 5821, "dieta": "Diabética II o hipocalórica", "registro": 1 },
        { "id": 5822, "dieta": "Hiposódica", "registro": 2 }
      ],
      "observaciones_canceladas": [{ "id": 3310, "producto": "Caldo de verduras" }],
      "peticiones_canceladas": [{ "id": 430, "producto": "Jugo de mora" }],
      "dieta_ya_enviada": false
    }
  }
}
```

- `dietas_reemplazadas` es una lista: un paciente puede tener varios registros en la lista de la franja (S-30) y se reemplazan todos. **Implementado** (P4, guía §7.6).
- `dieta_ya_enviada` es `true` si alguna dieta de la lista está `enviada` o `no_entregada` (`no_elaborada` no cuenta). Entonces, al confirmar, `justificacion` es obligatoria (400 si falta) y el evento lleva `cambio_dieta_enviada: true`.
- Con `confirmar: true` el servidor vuelve a bloquear y validar todo: si la dieta se envió entre el 409 y la confirmación, responde 400 por la justificación; si otra persona registró antes el cambio de dieta, 409 `cambio_dieta_repetido`.

---

## 9. Despacho y envíos (módulo `envios`, paquete P5)

| Método | Ruta | Roles | Qué hace | Vista |
|---|---|---|---|---|
| POST | `/envios` | `contratista` | Confirma un envío: de una sección completa o elemento por elemento | Diálogo Confirmar envío |
| GET | `/envios` | `contratista`, `hoteleria` | Historial de envíos. Filtros: `desde`, `hasta`, `franja_id`, `servicio_id`, `seccion_id`, `modo`, `origen`, `tardio`, `q`, `pagina`, `tamano` | Historial de envíos, Datos del periodo · Envíos |
| GET | `/envios/{id}` | `contratista`, `hoteleria` | Detalle: elementos que incluye, quién y cuándo, si fue tardío | Detalle del envío |
| POST | `/marcas-entrega` | `contratista` | Marca un elemento como no elaborado (antes de enviar) o no entregado (después), con justificación | Diálogo No elaborada, Diálogo No entregada |

### Reglas

- **Confirmar envío:**
  - Cuerpo, por sección: `{"modo": "seccion", "fecha", "franja_id", "seccion_id"}`. Incluye las dietas y observaciones de la versión definitiva y las peticiones de esa franja en la sección, que no estén enviadas ni marcadas.
  - Cuerpo, individual: `{"modo": "individual", "fecha", "franja_id", "elementos": [{"clase": "dieta", "id": 5821}, {"clase": "observacion", "id": 3310}, {"clase": "peticion", "id": 431}]}`.
  - Las dietas y observaciones solo se envían con la versión `definitiva` (409 `antes_del_corte`: "El almuerzo se puede enviar desde el corte, a las 11:00"). Las peticiones se envían en cualquier momento.
  - El servidor bloquea periodo, versión y elementos, en ese orden. Un elemento ya enviado o marcado responde 409 `ya_enviado` con quién y cuándo.
  - En la misma transacción, los elementos quedan `enviada` con su `envio_id`.
  - **Tardío:** si se confirma después del **fin de la franja** de sus elementos, el envío queda `tardio`. Se acepta hasta el **inicio de la siguiente franja normal** (para la última del día, la primera del día siguiente; para peticiones de una franja intermedia, la franja normal que la sigue). Después, 409 `envio_vencido` ("Los envíos del almuerzo se recibían hasta el inicio de las onces, 15:00; la novedad ya quedó para hotelería").
  - Periodo: ver 1.10. Evento `envio_confirmado`.
- **Marcar:** cuerpo `{"marca": "no_elaborada" | "no_entregada", "clase": "dieta" | "observacion" | "peticion", "id", "justificacion"}`.
  - Responde **200** con `{clase, id, estado, marcada_por, marcada_en}`: cambia el estado de un elemento y no crea un recurso nuevo, por eso no es 201.
  - `no_elaborada`: solo elementos sin enviar. No se liquida nunca.
  - `no_entregada`: solo elementos enviados. Se liquida o no según cómo se resuelva su novedad.
  - Cualquier usuario del contratista. `justificacion` obligatoria.
  - `envios` llama al servicio del módulo dueño del elemento (`programacion` o `peticiones`), que guarda el estado, quién, cuándo y la justificación. Evento `entrega_marcada`, que crea la novedad.
- **Sin conexión:** el contratista anota los envíos en el formato de contingencia y **él mismo lo sube** con `POST /cargas` (`tipo=contingencia`, `subtipo=pc02`; cualquier usuario del contratista, también con el periodo en revisión). Al incluirse, los envíos quedan con `origen = contingencia` y cierran solas las novedades `envio_sin_confirmar` que cubren.
- **Límite de envío:** la tarea `revisar_limites_envio` crea la novedad `envio_sin_confirmar` por cada sección con dietas sin enviar ni marcar cuando inicia la siguiente franja normal.

### Ejemplo: `POST /envios` (por sección)

```json
{ "modo": "seccion", "fecha": "2026-11-08", "franja_id": 6, "seccion_id": 41 }
```

Respuesta 201:

```json
{
  "id": 1204,
  "modo": "seccion",
  "fecha": "2026-11-08",
  "franja": { "id": 6, "nombre": "Almuerzo" },
  "servicio": { "id": 12, "nombre": "Piso 12" },
  "seccion": { "id": 41, "codigo": "12S", "nombre": "DOCE SUR" },
  "version": { "id": 77, "numero": 4 },
  "elementos": { "dietas": 18, "observaciones": 5, "peticiones": 2 },
  "tardio": false,
  "confirmado_por": { "id": 22, "nombre": "J. Ríos" },
  "confirmado_en": "2026-11-08T16:48:00Z"
}
```

---

## 10. Convenios (módulo `convenios`, paquete P6)

Un convenio es **médico + mes**: cupo del mes por comida (desayuno, almuerzo, cena, refrigerio) en días hábiles, fechas de fin de semana o festivo con almuerzo, tipo de menú (normal o vegetariano), especialidad («Servicio») y observaciones. Detalle y formato de los archivos en el modelo de datos, sección 10.

| Método | Ruta | Roles | Qué hace | Vista |
|---|---|---|---|---|
| GET | `/convenios?mes=` | `docencia`, `hoteleria` | Convenios del mes con médico, documento, especialidad, tipo de menú, cupos, comidas usadas por comida, fechas especiales y observaciones. Filtros: `mes` (obligatorio), `estado` (`vigente`, `terminado`), `servicio_medico_id`, `tipo_menu`, `q` (nombre o documento), `pagina`, `tamano` | Convenios del mes (Docencia), Médicos y convenios (hotelería) |
| GET | `/convenios/{id}` | `docencia`, `hoteleria` | Detalle con cupos, uso, fechas especiales e historial de cambios | Detalle del convenio |
| POST | `/convenios` | Líder de Docencia | Crea el convenio de un médico para un mes, por formulario: documento, nombre, mes, especialidad, tipo de menú, cupos, fechas especiales, observaciones y `motivo` | Nuevo convenio |
| PATCH | `/convenios/{id}` | Líder de Docencia | Edita cupos, fechas especiales, tipo de menú, especialidad u observaciones, con `motivo` | Editar convenio |
| POST | `/convenios/{id}/terminar` | Líder de Docencia | Termina el convenio del mes, con `motivo` | Diálogo Terminar convenio |
| GET | `/convenios/cambios` | `docencia` | Historial de cambios. Filtros: `desde`, `hasta`, `mes`, `cambio`, `origen` (`formulario`, `excel`), `q`, `pagina`, `tamano` | Historial de convenios |
| GET | `/servicios-medicos` | `docencia`, `hoteleria` | Especialidades de los médicos | Selectores |
| GET | `/festivos?anio=` | `docencia`, `hoteleria` | Festivos del año (`activo = true` por defecto; acepta `incluir_inactivos=true`): definen qué es día hábil para los cupos | Calendario de festivos |
| POST | `/festivos` | Líder de Docencia | Agrega un festivo, lo reactiva o corrige su nombre para una `fecha` fija (las semillas traen los festivos oficiales de Colombia), con `motivo` | Calendario de festivos |
| POST | `/festivos/{fecha}/deshabilitar` | Líder de Docencia | Deshabilita un festivo (`activo = false`, sin `DELETE`) si no pertenece a un periodo aprobado, con `motivo` | Calendario de festivos |

### Reglas

- **Excel:** cualquier usuario de Docencia, con `POST /cargas` (`tipo=convenios`) y dos campos: `mes` (AAAA-MM; el frontend lo sugiere con el nombre de la hoja o del archivo, como «JUNIO 2026») y `modo`:
  - `novedades` (por defecto): cada fila crea o modifica el convenio de ese médico en el mes; los demás no cambian; una columna que el archivo no trae (Servicio en las novedades) conserva su valor.
  - `reemplazar`: el archivo es la lista completa del mes; los convenios del mes que no vienen quedan `terminado`. El diálogo de confirmación dice cuántos se terminan.
- Lee los dos formatos (listado del mes y novedad del mes): ubica columnas por el texto del encabezado (filas 1 a 3, sin tildes ni espacios sobrantes), ignora «No.», lee el documento como texto y toma cada columna de fecha («Fechas Sábados y Domingos») por su número de día dentro del mes; «SI» = tiene almuerzo esa fecha. Cada fila queda `nuevo`, `modificado`, `sin_cambios`, `terminado` o con error.
- **Formulario** (crear, editar, terminar): solo el líder de Docencia, con `motivo`; editar exige `version`.
- Un convenio por médico y mes (409 `ya_existe`).
- No hay vigencias, tipos de convenio ni avisos de vencimiento: cada mes tiene sus propios convenios.
- Evento `convenio_actualizado`, que vuelve a calcular el estado frente al convenio de las comidas del mes en periodos no aprobados. Cambiar un festivo produce el mismo evento para su mes.
- Las comidas de médicos (incluido el refrigerio) no pasan por programación, cortes ni envíos: se registran en la sección 11.

---

## 11. Médicos y sus comidas (módulo `consumos_medicos`, paquete P7)

| Método | Ruta | Roles | Qué hace | Vista |
|---|---|---|---|---|
| GET | `/medicos?q=` | `hoteleria`, `docencia` | Busca médicos por nombre o documento, con el convenio del mes, su tipo de menú y las comidas usadas de cada cupo | Nueva comida de médico |
| GET | `/comidas-medicos` | `hoteleria` | Lista. Filtros: `desde`, `hasta`, `medico_id`, `franja_id`, `origen`, `estado_convenio` (`dentro`, `sin_convenio`, `sobre_limite`, `fuera_de_fecha`), `menu_de_convenio`, `con_marcacion`, `liquidable`, `q`, `pagina`, `tamano` | Comidas de médicos, Datos del periodo · Comidas |
| POST | `/comidas-medicos` | `hoteleria` | Registra una comida (médico, fecha, franja y, si el soporte lo dice, el menú) | Nueva comida de médico |
| GET | `/comidas-medicos/{id}` | `hoteleria` | Detalle con su marcación y sus cambios | Detalle de la comida |
| PATCH | `/comidas-medicos/{id}` | `hoteleria` | Modifica una comida, con `motivo` | Editar comida |
| GET | `/medicos/{id}/comidas` | `hoteleria`, `docencia` | Historial de consumo del médico frente a su convenio. Filtros: `desde`, `hasta`, `origen` | Comidas del médico |
| GET | `/medicos/{id}/comidas/exportar?formato=` | `hoteleria`, `docencia` | Exporta ese historial | Comidas del médico |
| GET | `/marcaciones` | `hoteleria` | Marcaciones del biométrico. Filtros: `desde`, `hasta`, `medico_id`, `con_comida`, `q`, `pagina`, `tamano` | Datos del periodo · Marcaciones |

### Reglas

- **Registrar y editar:** cualquier usuario de hotelería (es su operación). No se rechaza por falta de convenio: se guarda con `estado_convenio` y el frontend lo muestra antes de guardar con `/medicos?q=`:
  - día hábil: `dentro` mientras no pase el cupo del mes de esa comida; después, `sobre_limite`;
  - sábado, domingo o festivo: `dentro` solo si la fecha es una fecha especial del convenio; si no, `fuera_de_fecha` (no cuenta contra el cupo);
  - sin convenio del mes o con el convenio terminado: `sin_convenio`.
- **Menú:** el que hotelería digita del soporte físico (desayuno, almuerzo, cena o refrigerio, normal o vegetariano, con costos distintos); si no lo digita, sale del tipo de menú del convenio (`menu_de_convenio = true`).
- Una comida es única por médico, fecha y franja (409 `ya_existe` con quién la registró).
- Editar exige `version` y `motivo` y guarda campo, valor anterior, nuevo y usuario.
- Periodo: ver 1.10. Con el periodo en revisión, los cambios van por contingencia (`pc03`) o como ajuste.
- **Marcación:** el biométrico crea marcaciones (únicas por médico y hora) y las cruza con las comidas de la fecha y franja. Una comida es `liquidable` solo si está `dentro` del convenio y tiene marcación.
- Eventos `comida_registrada` y `comida_modificada`.

---

## 12. Cierre del periodo, novedades y ajustes (módulo `cierre`, paquetes P8 y P9)

| Método | Ruta | Roles | Qué hace | Vista | Tipo |
|---|---|---|---|---|---|
| GET | `/periodos/{id}` | `hoteleria` | Detalle: estado, forma de cierre, fuentes con su última carga, cargas tardías con lo que cambiaron (novedades nuevas y cerradas), revisión en curso, novedades abiertas por tipo y si está listo para aprobar | Detalle del periodo | 200 |
| GET | `/periodos/{id}/registros?fuente=` | `hoteleria` | Registros del periodo por fuente (`programacion`, `peticiones`, `envios`, `marcaciones`, `comidas`); delega en la consulta del módulo dueño con sus filtros | Datos del periodo (5 pestañas) | 200 |
| GET | `/periodos/{id}/registros/{fuente}/{registro_id}` | `hoteleria` | Trazabilidad de un registro: carga de origen, envío, marcas, ajustes | Trazabilidad del registro | 200 |
| POST | `/periodos/{id}/cerrar` | Líder de hotelería | Cierra el periodo a mano antes de su última fecha, con `justificacion`, y lanza el cruce | Diálogo Cerrar periodo | 202 |
| POST | `/periodos/{id}/aprobar` | Líder de hotelería | Aprueba el cierre | Aprobación del cierre | 200 |
| GET | `/novedades` | Todos salvo `admin_ti` (las que le llegan) | Bandeja. Filtros: `periodo_id`, `tipo`, `momento` (`operativa`, `cierre`), `estado`, `desde`, `hasta`, `servicio_id`, `pagina`, `tamano` | Bandeja de novedades, avisos de cada rol | 200 |
| GET | `/novedades/{id}` | Quien la recibe | Detalle con lo que pasó, la justificación de origen, los registros afectados, el valor en juego y su seguimiento | Detalle de la novedad | 200 |
| POST | `/novedades/{id}/seguimientos` | Quien la recibe | Anota un seguimiento | Detalle de la novedad | 201 |
| POST | `/novedades/{id}/cerrar` | `nutricion`, `enfermeria` | Cierra una novedad `muchas_peticiones` dejando las peticiones, con `observacion` | Detalle de la novedad | 200 |
| POST | `/novedades/{id}/resolver` | Líder de hotelería | Resuelve una novedad: se paga, no se paga o cierre informativo, con `observacion` y, si hace falta, un ajuste | Resolver novedad | 200 |
| POST | `/ajustes/previsualizar` | Líder de hotelería | Calcula el efecto de un ajuste en la liquidación sin guardarlo | Diálogo de ajuste | 200 |
| POST | `/ajustes` | Líder de hotelería | Registra un ajuste: añade, anula o modifica registros de un periodo no aprobado | Nuevo ajuste | 201 |
| GET | `/periodos/{id}/ajustes` | `hoteleria` | Historial de ajustes del periodo | Historial de ajustes | 200 |
| GET | `/ajustes/{id}` | `hoteleria` | Detalle: acción, registros antes y después, valor, observación, novedad y quién | Detalle del ajuste | 200 |

### Reglas

- **Cerrar:**
  - Automático: la tarea `cerrar_periodos` cierra a las 00:05 los periodos cuya última fecha ya pasó (`cierre_forma = automatico`).
  - Manual: solo el líder de hotelería, con `justificacion` (`cierre_forma = manual`).
  - Exige `abierto` y ninguna carga `aplicando` (409 `tarea_en_curso`). Deja el periodo en `cerrando` (bloqueo lógico) y responde 202.
  - El cruce crea las novedades de cierre (`comida_sin_convenio`, `comida_sobre_limite`, `diferencia_biometrico`). Es reiniciable: una novedad es única por periodo y clave.
  - Al terminar, el periodo queda `en_revision`. Evento `periodo_cerrado`.
- **Novedades:**

| Tipo | Momento | Llega a | Se cierra con |
|---|---|---|---|
| `muchas_peticiones` | Operativa | Nutrición, Enfermería, hotelería | `POST /novedades/{id}/cerrar` (Nutrición o Enfermería) o cancelando peticiones; si se cancelan todas, se cierra sola |
| `cambio_dieta_enviada` | Operativa | Nutrición, contratista, hotelería | `resolver` (líder de hotelería): se paga o no se paga |
| `no_elaborada` | Operativa | Nutrición, hotelería | `resolver` (líder de hotelería): cierre informativo, no se liquida |
| `no_entregada` | Operativa | Nutrición, hotelería | `resolver` (líder de hotelería): se paga o no se paga |
| `envio_sin_confirmar` | Operativa (al iniciar la siguiente franja normal) | Contratista, hotelería | `resolver` (líder de hotelería): se paga (con ajuste) o no; se cierra sola si llega la contingencia de envíos que lo cubre |
| `comida_sin_convenio` | Cierre | Docencia, hotelería | `resolver` (líder de hotelería): informativa, no se liquida |
| `comida_sobre_limite` | Cierre | Docencia, hotelería | `resolver` (líder de hotelería): informativa, no se liquida |
| `diferencia_biometrico` | Cierre | Hotelería | `resolver` (líder de hotelería): se confirma con ajuste o no se paga |

- **Resolver:** cuerpo `{"resultado": "se_paga" | "no_se_paga" | "informativa", "observacion", "ajuste": {…}?}`.
  - `resultado` debe ser uno de los permitidos para el tipo (400).
  - `ajuste` usa el mismo cuerpo de `POST /ajustes` sin `periodo_id` ni `novedad_id`; se registra en la misma transacción.
  - Una novedad ya resuelta responde 409 `ya_enviado` con quién y cuándo. No hay soporte ni autorizador: la responsabilidad es del líder.
  - Evento `novedad_resuelta` (y `ajuste_registrado` si trae ajuste).
- **Ajustes:** cuerpo `{"periodo_id", "novedad_id"?, "accion": "anadir" | "anular" | "modificar" | "valor", "observacion", "registros": [ … ]}`. Con `valor` no hay registros: lleva `concepto` (`dieta`, `adicional`, `menu_medico`, `otro`) y `valor` (positivo o negativo), como los montos que hoy se suman a mano a la factura.
  - Cada registro: `{"clase": "dieta" | "observacion" | "peticion" | "envio" | "comida_medico", "id"?, "datos"?}`. `anadir` lleva `datos` del registro nuevo; `anular`, `id`; `modificar`, `id` y los `datos` que cambian.
  - Solo en periodos `abierto` o `en_revision`. Los cambios los aplican los servicios de los módulos dueños; "anular" saca el registro de la liquidación.
  - `previsualizar` devuelve el valor que suma o resta, con el costo vigente en la fecha de cada registro ("Se pagan $ 441.600 (24 dietas × $ 18.400)").
  - Evento `ajuste_registrado`.
- **Aprobar:**
  - Bloquea el periodo y comprueba: estado `en_revision`, cero novedades abiertas (409 `novedades_abiertas`: "Quedan 7 novedades abiertas; resuélvelas antes de aprobar") y ninguna tarea en curso.
  - Queda `aprobado` con `aprobado_por` y `aprobado_en`. Desde ese momento, toda escritura con fecha en el periodo responde 409 `periodo_aprobado`.
  - Evento `periodo_aprobado`: liquidación final y reportes del periodo.

### 12.1 Datos tardíos en un periodo en revisión

Lo que no se subió a tiempo entra por las mismas cargas, mientras el periodo esté en `en_revision`. No hay endpoints aparte: cambian las reglas de validación y lo que pasa al incluir.

| Paso | Endpoint | Quién | Regla |
|---|---|---|---|
| 1. Ver qué falta | `GET /periodos/{id}`, `GET /novedades?periodo_id=` | `hoteleria`; Nutrición y Docencia ven las novedades que les llegan | El detalle muestra las fuentes y las novedades abiertas; cada novedad dice qué dato la cerraría |
| 2. Subir | `POST /cargas` con fechas del periodo | Cualquier usuario del rol de la fuente: Nutrición (listas y censo), Docencia (Excel de convenios), contratista (contingencia de envíos PC-02), hotelería (biométrico y contingencias PC-01 y PC-03). Enfermería no sube archivos: sus peticiones que faltaron se corrigen con un ajuste | El servidor busca el periodo de cada fila: si está `en_revision`, la carga queda `tardia = true` y `periodo_id` de ese periodo. En el Excel de convenios, que no tiene fecha de servicio, la carga es tardía si una vigencia que cambia toca un periodo en revisión; nunca cambia comidas de un periodo aprobado. Una carga no puede mezclar fechas de un periodo abierto y de uno en revisión (400: "Sube por separado lo del 31 oct y lo del 1 nov"). En los formatos de contingencia (PC-01, PC-02, PC-03), que traen la fecha en cada fila, las filas de otro periodo no rechazan la carga: quedan con la observación `fuera_del_periodo` y ese mismo mensaje, y el resto sigue ([DT P8-D1](../decisiones-tecnicas.md)) |
| 3. Revisar | `GET /cargas/{id}/observaciones` | El rol de la fuente | Observaciones propias de los datos tardíos: `fuera_del_periodo` (fecha de un periodo aprobado o de otro), `seccion_ya_enviada` (lista o PC-01 sobre una sección con envíos de esa fecha y franja), `ya_registrado` (envío, comida o marcación que ya existe). Esas filas no se pueden corregir para que entren: se aceptan con nota (quedan fuera) y, si hace falta, el líder hace un ajuste |
| 4. Incluir | Listas y censo: `POST /versiones-programacion/{id}/publicar`. Demás: `POST /cargas/{id}/aplicar` | El rol de la fuente | La versión tardía nace `definitiva`, sin corte (no aplica `corte_pasado`) y solo con las secciones permitidas. Las contingencias crean registros con `origen = contingencia`; los envíos quedan `tardio` |
| 5. Revisar el periodo | Automático: evento `datos_tardios_incluidos` → trabajo `revisar_periodo` | Sistema | Sobre las fechas de la carga: crea las novedades que aparezcan, cierra solas las abiertas que ya no aplican (estado `cerrada`, `cerrada_por_carga_id`, observación "Resuelta por la carga tardía …") y no toca las ya resueltas; si la carga las contradice, crea una novedad nueva para el líder. Mientras corre, `aprobar` responde 409 `tarea_en_curso` |
| 6. Resolver y aprobar | `POST /novedades/{id}/resolver`, `POST /ajustes`, `POST /periodos/{id}/aprobar` | Líder de hotelería | Igual que siempre |

Lo que **no** entra en un periodo en revisión (409 `periodo_en_revision`): peticiones extra, confirmar envíos o marcarlos, digitar o editar comidas de médicos, formularios de convenios, retirar versiones. Si no hay fuente confiable, se corrige con un ajuste.

**Interfaces** (revisión del prototipo del 29 nov). Estas pantallas faltaban y **quedaron hechas en Figma el 29 nov**, en escritorio y móvil (detalle en `docs/prototipo/figma-cambios-29nov.md`); la tabla queda como referencia de lo que cada una debe mostrar:

| Pantalla | Qué tiene hoy | Qué le falta |
|---|---|---|
| Hotelería · Detalle del periodo (en revisión) | Fuentes con "Ver datos", novedades y "Revisar novedades" | Acciones "Cargar biométrico" y "Cargar formato de contingencia" para ese periodo; sección "Datos tardíos" con cada carga tardía y cuántas novedades cerró o creó; estado "Revisando el periodo…" que deshabilita "Aprobar el cierre" |
| Hotelería · Cargar formato de contingencia | Tipo (hoy incluye envíos, que pasa al contratista), fecha, franja, motivo y archivo; subtítulo fijo "Periodo 1–15 nov." | Subtítulo con el periodo que sale de la fecha y un Aviso "Carga tardía: el periodo Octubre 2026 está en revisión"; quitar el PDF firmado (no hay soportes) |
| Hotelería · Cargar reporte del biométrico | Archivo; subtítulo fijo con el periodo actual | El mismo Aviso de carga tardía cuando las fechas del archivo caen en un periodo en revisión |
| Resultado de validación (biométrico, contingencia, listas) | Filas con error y "Corregir" | Filas `fuera_del_periodo`, `seccion_ya_enviada` y `ya_registrado`, que no se corrigen: se aceptan con nota y quedan fuera |
| Nutrición · Inicio y Cargar archivos | El inicio y la carga solo trabajan con hoy; tres archivos juntos y "Franja que actualiza"; sin fecha | Una entrada para cargar una fecha pasada ("Cargar lista de otra fecha", desde el inicio o el historial de versiones); fecha de servicio, una carga por archivo y el Aviso de carga tardía; revisar y publicar la versión tardía sin corte, diciendo qué secciones quedaron fuera |
| Docencia · Cargar Excel de convenios y su resultado | Sin mes ni modo; sin relación con periodos | Mes del archivo y modo (novedades o reemplazar); aviso "Cambia comidas del periodo Octubre 2026, en revisión" cuando aplique |
| Contratista · Por despachar | Sin exportación | "Descargar lista" (PDF por sección, en orden de prioridad) como guía de entrega |
| Contratista · Cargar contingencia de envíos | No existe (hoy la carga hotelería) | Entrada en el menú del contratista, la carga de PC-02 con el flujo común (subir, revisar, incluir), el aviso de carga tardía y su historial de cargas |
| Nutrición · Detalle de la dieta y Nuevo usuario | No hay cancelar dieta ni permisos por usuario | "Cancelar dieta" (botón Alerta y diálogo con motivo), visible solo con el permiso; casilla "Puede cancelar dietas" al crear un usuario de Nutrición (Administración TI y líder de Nutrición) |
| Bandeja y detalle de la novedad | Estados abierta y resuelta | Estado "Cerrada por una carga tardía" con el archivo que la cerró |

Ejemplo de `GET /periodos/{id}` (extracto):

```json
{
  "id": 22,
  "nombre": "Octubre 2026",
  "estado": "en_revision",
  "revision_en_curso": false,
  "cargas_tardias": [
    { "carga_id": 140, "tipo": "contingencia", "subtipo": "pc02", "archivo": "pc02_piso6_28oct.xlsx", "incluida_en": "2026-11-09T21:10:00Z", "novedades_cerradas": 1, "novedades_nuevas": 0 },
    { "carga_id": 141, "tipo": "biometrico", "archivo": "biometrico_29-31oct.xlsx", "incluida_en": "2026-11-10T13:40:00Z", "novedades_cerradas": 16, "novedades_nuevas": 2 }
  ],
  "novedades_abiertas": { "total": 3, "por_tipo": { "comida_sin_convenio": 1, "diferencia_biometrico": 2 } },
  "listo_para_aprobar": false
}
```

### Ejemplo: `POST /novedades/{id}/resolver` (envío sin confirmar)

```json
{
  "resultado": "se_paga",
  "observacion": "El contratista confirmó por radio la salida del carro; el sistema estuvo caído de 11:50 a 13:30.",
  "ajuste": {
    "accion": "anadir",
    "observacion": "Envío del almuerzo de DOCE SUR, 8 nov",
    "registros": [{ "clase": "envio", "datos": { "modo": "seccion", "fecha": "2026-11-08", "franja_id": 6, "seccion_id": 41 } }]
  }
}
```

---

## 13. Liquidación (módulo `liquidacion`, paquete P10)

| Método | Ruta | Roles | Qué hace | Vista | Tipo |
|---|---|---|---|---|---|
| GET | `/liquidacion` | `hoteleria` | Liquidación de un rango, agrupada. Parámetros: `desde`, `hasta`, `agrupar_por` (hasta dos de `concepto`, `subcategoria`, `area`, `servicio`, `seccion`, `especialidad`, `franja`, `producto`, `solicitante`, `fecha`), filtros `concepto`, `area_id`, `servicio_id`, `franja_id`, `solicitante`, `incluir_no_liquidable` | Liquidación por rango y análisis | 200 |
| GET | `/liquidacion/exportar?formato=` | `hoteleria` | Exporta la consulta anterior | Liquidación por rango | 200 o 202 |
| GET | `/periodos/{id}/liquidacion` | `hoteleria` | Liquidación del periodo: provisional mientras no esté aprobado, final después. Total y resumen por cada dimensión | Reporte de liquidación, Inicio de hotelería | 200 |
| GET | `/periodos/{id}/liquidacion/exportar?formato=&plantilla=` | `hoteleria` | Exporta la liquidación del periodo con fecha de generación y usuario. `plantilla`: `factura` (formato de hotelería: "DESAYUNO DIETA BLANDA (BL)", valor unitario, cantidad, total, por secciones y con impuesto) o `matriz` (días × dieta y tiempo de comida) | Reporte de liquidación | 202 |
| GET | `/servicios-prestados` | `hoteleria` | Detalle de lo servido. Filtros: `desde`, `hasta`, las mismas dimensiones, `liquidable`, `origen`, `pagina`, `tamano` | Detalle de la liquidación | 200 |

### Reglas

- Solo se liquida lo confirmado: dietas, observaciones y peticiones enviadas (no las no elaboradas; las no entregadas según su novedad) y comidas de médicos con marcación y dentro del convenio. Lo no liquidable se ve con `incluir_no_liquidable=true` y su `motivo_no_liquidable`.
- Toda consulta es una suma sobre `servicio_prestado`, que se alimenta con los eventos `envio_confirmado`, `entrega_marcada`, `novedad_resuelta`, `comida_registrada`, `comida_modificada`, `carga_aplicada`, `convenio_actualizado` y `ajuste_registrado`. La respuesta trae `calculada_en` y `pendientes: true` si hay eventos por procesar.
- Valor de cada línea: cantidad × costo vigente del ítem **en esa franja** (los adicionales tienen un solo costo), más el impuesto vigente del concepto. Las respuestas traen `subtotal`, `impuestos`, `ajustes` y `total`.
- Conceptos: `dieta` (subcategorías hospitalización y urgencias), `adicional` (observación, producto, dieta adicional) y `menu_medico`. Solicitantes: Dinámica, Nutrición, Enfermería, contingencia, hotelería (ajustes).
- Rango de hasta 366 días.
- Al aprobar el periodo se guarda la foto final; la provisional del periodo actual se rehace al pedirla si cambió algo.
- El cálculo debe coincidir al 100 % con el cálculo manual verificado (RNF-08): prueba de aceptación con las cantidades y precios de la factura de octubre 2026. Redondeo a pesos al final, no por línea.
- El Excel exportado incluye subtotales y total como fórmulas escritas por el sistema, para que hotelería pueda verificarlos.

### Ejemplo: `GET /liquidacion?desde=2026-11-01&hasta=2026-11-07&agrupar_por=concepto,franja`

```json
{
  "desde": "2026-11-01",
  "hasta": "2026-11-07",
  "calculada_en": "2026-11-08T20:10:00Z",
  "pendientes": false,
  "subtotal": 44812450.12345,
  "impuestos": 375849.87655,
  "ajustes": 0,
  "total": 45188300,
  "registros": 9214,
  "grupos": [
    { "concepto": "dieta", "franja": "Almuerzo", "registros": 1652, "valor": 30396800.00 },
    { "concepto": "adicional", "franja": "Entre almuerzo y onces", "registros": 214, "valor": 963000.00 },
    { "concepto": "menu_medico", "franja": "Almuerzo", "registros": 1180, "valor": 4107000.00 }
  ]
}
```

---

## 14. Reportes (módulo `reportes`, paquete P11)

| Método | Ruta | Roles | Qué hace | Vista | Tipo |
|---|---|---|---|---|---|
| GET | `/reportes/desempeno` | `hoteleria` | Desempeño de un periodo (`periodo_id`) o un rango (`desde`, `hasta`): dietas por especialidad, cumplimiento y tardanza de envíos por servicio y franja, peticiones extra enviadas dentro del plazo del contrato (`peticiones_plazo_entrega_min`), no elaboradas y no entregadas, peticiones por servicio y producto, novedades por tipo, contingencias, comidas de médicos frente a convenios | Reportes de desempeño | 200 |
| GET | `/reportes/desempeno/exportar?formato=` | `hoteleria` | Exporta el reporte | Reportes de desempeño | 200 o 202 |
| GET | `/reportes/consumo` | `hoteleria` | Consumo de un periodo o rango: totales diarios por tiempo de comida y su promedio; por piso y por área; residentes e internos por día y comida; costo de la ración diaria por paciente (valor del día entre camas ocupadas del censo); proyección del mes (a la fecha, por día, si se mantiene el ritmo) | Reportes de consumo | 200 |
| GET | `/reportes/presupuesto` | `hoteleria` | Ejecución del contrato por vigencia anual: valor, ejecutado (liquidaciones aprobadas más la provisional) y saldo | Reportes · Presupuesto | 200 |
| GET | `/reportes` | `hoteleria` | Reportes guardados. Filtros: `tipo`, `periodo_id`, `desde`, `hasta`, `pagina`, `tamano` | Historial de reportes | 200 |
| GET | `/reportes/{id}` | `hoteleria` | Un reporte guardado con sus cifras | Historial de reportes | 200 |

### Reglas

- Se guardan como datos (`reporte.datos`) los reportes de liquidación y desempeño de cada periodo al cerrarlo y al aprobarlo, y el último del periodo actual. Los de periodos aprobados no cambian.
- Un rango que no corresponde a un periodo se calcula al pedirlo y no se guarda.
- Cada exportación queda en la bitácora.
- **Filtros de desempeño, consumo y presupuesto** (Implementado, P11 T2): `periodo_id` **o** `desde`/`hasta` (tope 366 días → 400 `rango_invalido`; los dos a la vez → 400 `datos_invalidos`; otro filtro → 400 `filtro_no_permitido`; periodo inexistente → 404). Permiso `reportes.consultar` (`hoteleria`, `hoteleria_lider`), sin alcance por servicio.
- **Respuesta** (Implementado): cabecera `periodo_id`, `periodo_estado`, `desde`, `hasta`, `dias` y `fuentes_pendientes` (módulos cuya lectura aún no está conectada; su sección sale en `null`). Montos y porcentajes como **texto decimal** con 2 decimales, redondeo mitad hacia arriba (`"1003.05"`), nunca `float`. División por cero → `null` (ración, porcentajes) o `"0.00"` (proyección). Supuestos S-44 a S-47.
- **Fotos** (Implementado, P11 T3): `GET /reportes/desempeno?periodo_id=` de un periodo `abierto` actualiza su foto «actual» (D6, S-48); `periodo_cerrado` y `periodo_aprobado` guardan las de cierre y la final (inmutable). Una sola `vigente` por `(periodo_id, tipo)`, guardada con `SELECT … FOR UPDATE` sobre `ix_reporte_periodo_tipo` (D8). `GET /reportes` devuelve las fotos sin cifras (`momento`: `actual`, `cierre` o `aprobacion`), de la más reciente a la más antigua; con `periodo_id` no se filtra por fechas y no se combina con ellas (400). `GET /reportes/{id}` solo casa con números (`/reportes/texto` → 404) y trae `datos`.
- **`/reportes/desempeno/exportar?formato=xlsx|pdf`** (Implementado): mismos filtros y permiso que el reporte; tabla «Sección, Concepto, Indicador, Valor»; no guarda foto. Servicios y productos salen por id hasta que los puertos traigan nombres.

---

## 15. Administración de usuarios y roles (módulo `acceso`, paquete P1)

| Método | Ruta | Roles | Qué hace | Vista |
|---|---|---|---|---|
| GET | `/usuarios` | `admin_ti`; cada líder (solo su rol) | Lista de usuarios. Filtros: `rol`, `estado`, `q` (nombre o usuario), `sin_actividad` (días), `pagina`, `tamano` | Usuarios |
| POST | `/usuarios` | `admin_ti`; cada líder (solo su rol general) | Crea un usuario con rol, dependencia (informativa), vigencia de acceso y permisos otorgables (`permisos_extra`, hoy solo `dietas.cancelar` para Nutrición), con `motivo`. Envía el correo de bienvenida en segundo plano | Nuevo usuario |
| GET | `/usuarios/{id}` | `admin_ti`; cada líder (solo su rol) | Detalle: datos, rol y permisos, último ingreso, último cambio de contraseña y cambios | Detalle del usuario |
| PATCH | `/usuarios/{id}` | `admin_ti` | Edita datos, rol, vigencia o permisos otorgables, con `motivo` | Editar usuario |
| POST | `/usuarios/{id}/desactivar` | `admin_ti` | Desactiva la cuenta sin perder su historial y cierra sus sesiones, con `motivo` | Diálogo Desactivar usuario |
| POST | `/usuarios/{id}/reactivar` | `admin_ti` | Reactiva una cuenta desactivada (el "Deshacer" de la notificación) | Notificación de desactivación |
| POST | `/usuarios/{id}/restablecer-contrasena` | `admin_ti` | `modo`: `enlace` o `temporal`, con `motivo` | Restablecer contraseña |
| GET | `/usuarios/cambios` | `admin_ti` | Historial de creaciones, ediciones, desactivaciones, reactivaciones, cambios de rol y restablecimientos. Filtros: `desde`, `hasta`, `accion`, `q`, `pagina`, `tamano` | Historial de usuarios y permisos |
| GET | `/roles` | `admin_ti` | Roles con lo que pueden hacer, alcance, permisos reservados al líder y usuarios activos | Roles y permisos |
| GET | `/roles/{id}` | `admin_ti` | Detalle del rol: permisos y usuarios que lo tienen | Detalle del rol |

### Reglas

- **Permisos por usuario:** `permisos_extra` solo acepta permisos otorgables del rol del usuario (400 si no). El líder los otorga solo al crear; después solo `admin_ti` los cambia. Quedan en el historial de usuarios.
- Solo `admin_ti` crea líderes y edita, desactiva, reactiva o restablece cuentas. Un líder que intenta crear un usuario de otro rol o un líder responde 403 `sin_permiso`.
- `creado_por` guarda quién creó la cuenta.
- Todo cambio sobre una cuenta exige `motivo`, que queda en el historial (por ejemplo, "jrios.ext, caso 4521 de la mesa de ayuda").
- Vocabulario: "creación de usuario" y "desactivación", nunca "alta" ni "baja".
- Un usuario no se puede desactivar a sí mismo ni cambiar su propio rol (409 `operacion_no_permitida`). El usuario técnico `sistema` está protegido contra edición, desactivación y restablecimiento (409 `operacion_no_permitida`) y excluido de `GET /usuarios`. Editar exige `version`.
- En `usuario_permiso` (`sgda_app` tiene `DELETE` explícito por ser tabla pivote sin borrado lógico), el historial de cambios queda registrado en `cambio_usuario` y `bitacora`.
- Los roles y sus permisos se cargan con las semillas; no se editan en el MVP.

---

## 16. Historiales y consultas: qué endpoint usa cada pantalla

| Pantalla | Rol | Endpoint |
|---|---|---|
| Historial de dietas | Nutrición, Enfermería, hotelería | `GET /dietas-programadas` |
| Ficha del paciente e historial de consumo | Nutrición, Enfermería | `GET /pacientes/{id}`, `GET /pacientes/{id}/consumos` |
| Historial de peticiones extra | Nutrición, Enfermería, hotelería | `GET /peticiones-extra` |
| Historial de versiones publicadas | Nutrición | `GET /versiones-programacion` |
| Historial de cargas | Nutrición, Docencia, hotelería | `GET /cargas?tipo=` |
| Historial de envíos | Contratista, hotelería | `GET /envios` |
| Bandeja de novedades | Todos los que las reciben | `GET /novedades` |
| Historial de convenios | Docencia | `GET /convenios/cambios` |
| Comidas del médico | Hotelería, Docencia | `GET /medicos/{id}/comidas` |
| Historial de ajustes | Hotelería | `GET /periodos/{id}/ajustes` |
| Liquidación por rango | Hotelería | `GET /liquidacion` |
| Historial de reportes | Hotelería | `GET /reportes` |
| Historial de usuarios y permisos | Administración TI | `GET /usuarios/cambios` |

Las listas aceptan `…/exportar?formato=xlsx` con los mismos filtros.

**Exportaciones (Implementado, P11 T3b):** todas se montan en `reportes/api.py` y leen del servicio del dueño de la lista (o de su puerto mientras P4, P5 y P9 no estén en `main`) con el mismo usuario y filtros: heredan su permiso, alcance, 403 y 404. Rutas: `/dietas-programadas/exportar`, `/pacientes/{id}/consumos/exportar`, `/peticiones-extra/exportar`, `/versiones-programacion/exportar`, `/cargas/exportar`, `/envios/exportar`, `/novedades/exportar`, `/convenios/cambios/exportar`, `/medicos/{id}/comidas/exportar`, `/periodos/{id}/ajustes/exportar`, `/reportes/exportar` y `/usuarios/cambios/exportar`. Las de liquidación son de P10.
- `formato`: `xlsx` o `pdf` (otro → 400). Filtro no declarado → 400 `filtro_no_permitido`. Lista cuyo puerto no está conectado → 503 `servicio_no_disponible`.
- Columnas fijas por lista: nunca historia clínica ni documento; los textos clínicos (dieta ordenada, observaciones, restricciones) solo para quien ve datos de salud, nunca Hotelería. Las franjas salen por nombre.
- **Sombreadas (Pendiente, dueños):** `/dietas-programadas/exportar`, `/versiones-programacion/exportar` y `/cargas/exportar` las toma hoy el `/{id}` (sin `:int`) de su dueño y responden 422; igual `/novedades/exportar` cuando entre P9. Lo vigila `test_rutas_exportar.py` (D7).

---

## 17. Eventos que producen los endpoints

Referencia para quien escucha eventos (detalle en los lineamientos técnicos, sección 6).

| Evento | Lo publica | Lo escuchan |
|---|---|---|
| `version_publicada`, `version_retirada`, `version_definitiva` | Publicar, retirar; tarea `marcar_versiones_definitivas` | (avisos por consulta) |
| `peticion_registrada`, `peticion_modificada`, `peticion_cancelada` | Endpoints de peticiones | `cierre` (crea `muchas_peticiones` o `cambio_dieta_enviada`; cierra sola una `muchas_peticiones` sin peticiones) |
| `envio_confirmado` | `POST /envios`, carga de contingencia `pc02` (contratista) | `liquidacion` |
| `dieta_cancelada` | `POST /dietas-programadas/{id}/cancelar` | (avisos por consulta) |
| `entrega_marcada` | `POST /marcas-entrega` | `cierre` (crea `no_elaborada` o `no_entregada`), `liquidacion` |
| `limite_envio_pasado` | Tarea `revisar_limites_envio` | `cierre` (crea `envio_sin_confirmar`) |
| `datos_tardios_incluidos` | Fin de `/aplicar` o publicación de una versión tardía, con el periodo en revisión | `cierre` (trabajo `revisar_periodo`: crea y cierra novedades) |
| `comida_registrada`, `comida_modificada` | Endpoints de comidas, carga `pc03` | `liquidacion` |
| `carga_aplicada` | Fin del trabajo de `/cargas/{id}/aplicar` | `liquidacion`; `cierre` (si la carga es tardía, vuelve a correr el cruce de lo afectado) |
| `convenio_actualizado` | Formulario y carga de convenios | `consumos_medicos` (recalcula el estado frente al convenio), `liquidacion` |
| `novedad_resuelta`, `ajuste_registrado` | Resolver y ajustes | `liquidacion` |
| `periodo_cerrado` | Fin del cruce | `reportes` (guarda los del periodo) |
| `periodo_aprobado` | `POST /periodos/{id}/aprobar` | `liquidacion` (foto final), `reportes` |
| `contrasena_solicitada`, `usuario_creado` | `/auth/recuperar-contrasena`, `POST /usuarios` | `acceso` (correo) |

---

## 18. Pendientes

Por confirmar (archivo `docs/supuestos-por-confirmar.md`): formato digital de las listas de Dinámica (S-28), columna «Espacio Servicio de Alimentos» (S-35) y que Nutrición configure el corte y las peticiones (S-27).

Resueltos con el cliente el 29 nov: adicionales en franjas intermedias, prioridad configurable, envío tardío (hasta el inicio de la siguiente franja normal), antelación de las peticiones (30 minutos de valor inicial), cancelar dietas con permiso por usuario (solo Nutrición, hasta el corte) y contingencia de envíos subida por el contratista.

1. **Pantallas:** las vistas de prioridad, reglas de franjas, equivalencias de textos, lista real de Dinámica, datos tardíos, cancelar dieta, ficha del paciente, permisos por usuario, contingencia del contratista, contrato, impuestos, incremento de precios, convenios por mes y festivos quedaron en Figma el 29 nov (escritorio y móvil). Falta revisarlas con el cliente.
2. **Supuestos:** lo que aún no confirma el cliente está en `docs/supuestos-por-confirmar.md` (S-01 a S-37); cada endpoint que dependa de uno lo implementa configurable (lineamientos, sección 13.7).
