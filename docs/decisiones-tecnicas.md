# Decisiones técnicas del MVP · SGDA

Acordadas con el equipo y el cliente entre el 26 y el 29 nov 2026. Base para los lineamientos técnicos (`docs/guias/lineamientos-tecnicos.md`), el mapa de API v2.6.1 (`docs/api/mapa-api.md`) y el modelo de datos v1.6.1 (`docs/modelo/modelo-datos.md`); lo que falta confirmar con el cliente está en `docs/supuestos-por-confirmar.md`. En el repositorio van en `docs/` (ver la ubicación al inicio de cada archivo). Plan de construcción: https://claude.ai/artifact/1gpUa2yHV8nYrEH8i7fBff

## Aprobado

### Frontend y servidor web
- Frontend: React + Vite, en JavaScript. TanStack Query para datos del servidor. Un único cliente HTTP (`src/api/cliente.js`) que pone cookie, token CSRF e Idempotency-Key y traduce 400/401/403/404/409.
- Servidor web: Nginx como proxy inverso; mismo dominio para frontend y `/api/v1`. Archivos con hash: `immutable` un año; `index.html`: `no-cache`. Encabezados: CSP estricta sin `unsafe-inline` en scripts, `nosniff`, `Referrer-Policy: same-origin`, `frame-ancestors 'none'`. gzip/brotli (no en xlsx, pdf, imágenes). Registro de accesos con `$uri` (sin parámetros).
- F1 incluye el kit de referencia del prototipo en `docs/prototipo/` (por paquete; imágenes y ficha por pantalla). No se exporta código desde Figma.
- Guías en `docs/guias/` (lineamientos técnicos, guía de documentación y `paquetes/` para guías de paquetes específicos); mapa de API en `docs/api/`; modelo de datos en `docs/modelo/`.

### Backend
- Monolito modular en Python con FastAPI, SQLAlchemy 2 (endpoints síncronos `def`), Alembic y Pydantic.
- Despliegue: Gunicorn (proceso supervisor) con trabajadores Uvicorn (unos 4 procesos, cada uno con el backend completo); procesos × tamaño del pool < `max_connections` de MySQL.
- Capas por módulo: `api.py`, `servicio.py`, `repositorio.py`, `modelos.py`, `esquemas.py`, `dominio.py`.
- Acoplamiento (verificado con import-linter): solo se importa el servicio público de otro módulo; cada tabla tiene un solo módulo que escribe; solo hacia niveles inferiores.
- Lectores de carga registrados en `cargas` (listas de Dinámica, censo, Excel de convenios, biométrico, contingencia).
- Todo lo que cambia con el contrato (tarifas por tiempo de comida, impuestos, franjas y horarios, cortes, ventanas, límites, antelaciones, umbrales, equivalencias de textos de las listas) va en la base de datos.
- Módulo `inicio` (nivel 1): `/panel` y `/notificaciones`; cada módulo registra sus proveedores de resumen y de avisos por rol.
- El ejemplo de módulo con SQLAlchemy va en la guía como código de muestra, no como módulo real.

### Eventos y trabajos
- Eventos: síncrono en la transacción cuando el usuario necesita el resultado o debe ser atómico; evento asíncrono tras confirmar para efectos que pueden esperar; trabajos en segundo plano para tareas pesadas. Eventos en pasado, solo con identificadores, manejadores idempotentes.
- Cola de trabajos y eventos: tabla en MySQL + proceso trabajador (sin Redis ni Celery). El trabajador toma trabajos con `SELECT … FOR UPDATE SKIP LOCKED`.
- Ninguna petición hace trabajo pesado; validación de cargas, cruce de cierre, liquidación y exportaciones grandes van en segundo plano con estado consultable. RNF-17 se mide de la subida al resultado.
- Trabajador de segundo plano: proceso aparte con el mismo código e imagen del backend pero otro punto de entrada (`python -m sgda.trabajador`), sin servidor HTTP. Solo él ejecuta trabajos y tareas programadas; los trabajadores Uvicorn solo encolan. Lo arranca y reinicia Docker Compose (`restart: unless-stopped`). Escribe un latido; el endpoint de salud y la alerta de RNF-16 revisan el latido, los pendientes y la antigüedad del más viejo.
- Préstamo de trabajos corto (unos 2 min), renovado mientras avanza con un UPDATE condicionado al dueño. Reintentos con espera creciente, máximo de intentos y estado "fallido".
- Todo trabajo es reiniciable desde cero sin efecto doble o reanudable con punto de control guardado en la misma transacción que su lote. Bloqueo lógico mientras corre.
- Tareas programadas: versiones definitivas al corte, franjas terminadas (envío sin confirmar), cierre automático de periodos, vigilancia de transacciones y depuración de tablas técnicas.

### Concurrencia y base de datos
- Bloqueo optimista (columna `version`, 409) para ediciones; bloqueo pesimista (`SELECT … FOR UPDATE`) para cambios de estado críticos, con transacción corta, volver a comprobar tras bloquear, orden fijo (periodo → versión → envío → registros), `innodb_lock_wait_timeout` de unos 5 s, reintento único ante deadlock, restricción única + Idempotency-Key y 409 que dice quién hizo qué y cuándo.
- Toda escritura con fecha toma `FOR SHARE` sobre su periodo y aplica la regla del estado (abierto: todo; cerrando: nada; en revisión: cargas de fuentes confiables, resoluciones, ajustes y aprobación; aprobado: nada). Cerrar y aprobar toman `FOR UPDATE`.
- Reglas de "uno por…" con restricciones únicas, incluidas columnas generadas que valen `NULL` cuando la regla no aplica.
- `usuario_actual` usa su propia sesión de base de datos corta.
- Bloqueos retenidos demasiado tiempo: transacción solo dentro del caso de uso; tiempo máximo de Gunicorn; `wait_timeout` y `pool_recycle`/`pool_pre_ping`; vigilancia de `information_schema.innodb_trx` (alerta a 10 s, corte a 60 s); tareas largas con bloqueo lógico y lotes.
- Filtros de listas: lista blanca de filtros; rango de fechas obligatorio con tope (93 días; 366 en consultas agrupadas); índices compuestos por forma de consulta; `q` acotado; paginación con tamaño máximo; revisión con EXPLAIN sobre datos semilla de un año.
- Archivos: MinIO en la red del hospital; metadatos en ARCHIVO; nunca BLOB en MySQL. Solo archivos de carga y exportaciones (no hay soportes). Subidas y descargas por el backend, con permiso y bitácora. Sin enlaces firmados.

### Seguridad
- Sesión: cookie de sesión de servidor (`HttpOnly; Secure; SameSite=Strict`) guardada en MySQL (como hash), con token CSRF. No JWT. Vence tras 10 min sin uso, configurable por Administración TI; máximo 12 h.
- **Sin verificación en dos pasos en ningún rol** (decisión del cliente, 28 nov).
- Contraseñas: Argon2id con `argon2-cffi` (m = 19 MiB, t = 2, p = 1) y rehash al ingresar si cambian los parámetros. Enlaces de recuperación como hash, de un solo uso, 30 min. No se reutilizan las últimas 5.
- Permisos: el código revisa el permiso, nunca el nombre del rol. Los permisos reservados al líder solo se asignan a los roles líder.
- Exportaciones a Excel: texto de usuarios forzado como texto (XLSX) o con `'` (CSV); al leer Excel nunca se evalúan fórmulas.
- Cifrado: TLS hacia el navegador y, en la red interna, hacia MySQL y MinIO; en reposo, cifrado de InnoDB, de MinIO y de respaldos. Ninguna columna cifrada en el MVP; tokens y sesiones con hash. Del paciente solo se guardan nombre, edad e historia clínica (no el documento).
- Secretos: secretos de Docker Compose (`/run/secrets`); `.env` solo para configuración no secreta; gestor de contraseñas del equipo para los de desarrollo; TI del hospital custodia los de producción; `gitleaks`.
- Dependencias: archivos de bloqueo; `pip-audit` y `npm audit` en cada pull request y cada semana; Dependabot o Renovate; pocas dependencias.

### Avisos
- Consulta periódica de `GET /notificaciones?desde=` cada 20–30 s (304 si nada nuevo), para todos los roles salvo Administración TI. El contratista recibe versiones, peticiones y novedades; los demás, las novedades que les llegan. La "vista por la cocina" se guarda en la tabla del dueño.

## Módulos (nivel: módulo)
0 core · 1 auditoria, acceso, archivos, inicio · 2 cargas, parametros (incluye PERIODO) · 3 programacion, convenios · 4 peticiones, consumos_medicos · 5 envios · 6 cierre · 7 liquidacion, reportes. Internos: core y auditoria.

## Respuestas del cliente (28 y 29 nov 2026)

Detalle completo en el modelo de datos v1, sección 2.

### Roles y líderes
- Un rol líder por cada rol salvo Administración TI. Solo Administración TI crea líderes y edita, desactiva o restablece cuentas; el líder solo crea usuarios de su rol.
- Criterio: fuente confiable u operación propia del rol → cualquier usuario del rol; lo que se agrega o modifica directamente → el líder. Las peticiones extra quedan fuera del criterio.
- Cualquier usuario: Nutrición corrige inconsistencias de cargas; el contratista confirma envíos y marca no elaborada o no entregada; hotelería carga biométrico y contingencias y digita comidas de médicos; Docencia carga el Excel de convenios.
- Datos tardíos (periodo en revisión): los sube cualquier usuario del rol de la fuente (Nutrición, Docencia, contratista, hotelería).
- Solo el líder: Nutrición, prioridad, corte y ventana de dietas, reglas de peticiones y equivalencias de textos (S-27); Docencia, el formulario de convenios y el calendario de festivos; hotelería, parámetros del contrato, cierre manual, novedades que afectan la liquidación, ajustes y aprobación.
- Ajustes sin autorizador ni soportes: la responsabilidad es del líder; solo llevan observación.
- La contingencia es una fuente confiable, no un ajuste: la de envíos la sube el contratista y las de dietas y comidas de médicos, hotelería; se registra quién la sube.

### Censo y alcance (29 nov)
- Dos censos (hospitalización y urgencias), tres veces al día; cada franja usa el censo más reciente de su área antes de su corte (noche → desayuno; mañana → media mañana y almuerzo; mediodía → onces y cena).
- Formato: .xls (Excel 97-2003), reporte por secciones con código (dígitos = piso) y totales de control; se lee con `xlrd`. Se guardan cama, número de ingreso, historia, nombre, edad, fecha de ingreso y especialidad; CAT, GRAD, FUERZA, DIAS y diagnóstico no pasan a la base. El archivo original se guarda y solo Nutrición lo descarga.
- Especialidad como dato del paciente y dimensión de reportes y liquidación (dietas por especialidad).
- Enfermería y Nutrición no están atadas a un piso ni a una sección.

### Programación
- Por fecha y franja; versiones armadas con cargas parciales por sección (cada lista dice sus secciones en los títulos). Varias cargas por fecha y franja.
- Nutrición carga, descarta (antes de publicar), publica y retira hasta el corte (antelación antes de la franja); al corte la versión pasa a definitiva. No hay dietas sueltas.
- De las observaciones de las listas se cobran aparte solo los adicionales del catálogo que el sistema reconoce; el resto queda como texto para el contratista (S-32).
- Secciones ("triángulos") desde el censo, en el MVP. Prioridad configurable por el líder de Nutrición: criterios en orden (por defecto Niños < 18, Adultos mayores ≥ 60, Maternidad, UCI, Urgencias), qué secciones van en cada criterio y el orden entre ellos (29 nov).
- Del paciente solo se guarda la historia clínica como identificador; las dietas de las listas se reconocen con equivalencias de textos (S-31).

### Cancelar dietas
- Nutrición puede cancelar una dieta de la lista si su usuario tiene el permiso `dietas.cancelar`, que se otorga al crear el usuario (no viene con el rol). Solo usuarios de Nutrición; hasta el corte de la franja, con motivo, si no se ha enviado (29 nov).

### Peticiones extra
- En franjas intermedias se pide cualquier adicional, nunca dietas; las dietas de una franja se piden hasta su fin más una ventana configurable (supuesto: por el líder de Nutrición, S-27). Antelación de modificación configurable (30 min de valor inicial) (29 nov).
- Hora de entrega: "Ahora", una franja o una hora; franjas intermedias generadas por el sistema para los huecos y los extremos del día.
- Modificables o cancelables hasta la hora de entrega menos una antelación general; "Ahora" no se modifica.
- Una por paciente, producto y franja; límite de cantidad por petición propio de cada producto.
- Pueden pedir una dieta (subcategoría "dieta adicional"): reemplaza la de la lista y cancela sus observaciones y las demás peticiones de la franja; si ya se envió, justificación y novedad; un cambio de dieta por franja.
- 3 productos distintos (configurable) → novedad "muchas peticiones", que Nutrición o Enfermería cierran o resuelven cancelando.

### Envíos
- Tardío = confirmado después del fin de su franja; se acepta hasta el inicio de la siguiente franja normal, sin configuración aparte (29 nov).
- La contingencia de envíos (PC-02) la sube el contratista; las de dietas y comidas de médicos, hotelería (29 nov).
- Solo después del corte, con la versión definitiva; por sección o dieta por dieta. Los tardíos se aceptan y se miden.
- No elaborada (antes de enviar; no se liquida) y no entregada (después; según la novedad), con justificación.
- "Envío sin confirmar" al terminar la franja es una novedad operativa.

### Novedades
- Operativas: muchas peticiones, cambio de dieta enviada, no elaborada, no entregada, envío sin confirmar. De cierre: comida sin convenio, comida sobre el límite, diferencia con el biométrico (comida sin marcación). Se quitó "marcación sin comida" y "petición duplicada".
- Llegan al rol o roles competentes y a hotelería.

### Periodo, liquidación y reportes
- Periodo mensual por defecto (configurable). Abierto → cerrando → en revisión → aprobado. Cierre automático al pasar la última fecha o manual por el líder con justificación; aprueba el líder.
- En revisión se pueden subir datos tardíos de fuentes confiables con fechas dentro del periodo; el trabajo `revisar_periodo` crea las novedades nuevas y cierra solas las abiertas que ya no aplican, sin tocar las resueltas. Una lista tardía no reemplaza secciones ya enviadas.
- Solo se liquida lo confirmado (enviado; comidas con marcación y dentro del convenio). Lo que sale del convenio no se liquida pero cuenta para análisis.
- Liquidación por rango variable, con análisis por área, sección, franja, concepto, producto y solicitante, sobre una tabla de servicios prestados.
- Reportes guardados como datos: los de periodos cerrados y el último del periodo actual.

### Convenios y médicos
- "Convocatorias" = convenios. Docencia: formulario (líder) y Excel para añadir, modificar o terminar (cualquier usuario).
- Convenio = médico + mes (archivos reales de Docencia, 29 nov): cupo del mes por comida en días hábiles (desayuno, almuerzo, cena, refrigerio), fechas de fin de semana y festivo con almuerzo, tipo de menú (normal o vegetariano, con costos distintos), especialidad y observaciones. Sin tipos de convenio, vigencias ni avisos.
- Docencia sube cada mes un listado o novedades; por defecto cada archivo trae cambios, con opción de reemplazar el mes completo.
- El refrigerio es una comida de médicos de turno nocturno, con costo propio. Las comidas de médicos no usan la lógica de dietas y envíos (corte, versiones, envíos).
- No se maneja tipo de convenio: Docencia no lo especifica.
- El menú de la comida es el que hotelería digita del soporte; si no lo digita, sale del convenio. Un médico no repite la misma comida en un día. Festivos de Colombia en un calendario que mantiene el líder de Docencia.
- Marcaciones únicas por médico y hora.

### Contrato, precios y liquidación (factura de octubre y contrato 2026-2030, 29 nov)
- Contrato nuevo del 1 dic 2026 al 31 jul 2030, valor $50.220.549.420 repartido por vigencias anuales; el sistema muestra ejecución y saldo por vigencia.
- Precio por ítem y tiempo de comida (dietas y menús de médicos); adicionales con un solo precio. Precios con 5 decimales; se redondea solo el total.
- Impuestos por concepto configurables por el líder de hotelería (hoy, 8 % de impuesto al consumo en residentes e internos).
- Incrementos de precio (IPC, otrosíes) aplicables a todo el catálogo desde una fecha.
- Ajuste de solo valor, además de los ajustes sobre registros.
- Franjas y horarios del contrato como semillas, todo configurable: pacientes con seis tiempos (incluido refrigerio nocturno de diabéticos) y médicos con cuatro. Ventanas de dietas adicionales del contrato (30, 90 y 0 minutos).
- Reportes que hoy hace hotelería en Excel: matriz del mes, totales diarios y promedio, por piso y área, residentes, costo de la ración por paciente-día, proyección del mes, presupuesto y factura en su formato. Indicador de oportunidad: peticiones entregadas en 30 minutos (configurable).
- Prueba de aceptación de la liquidación con la factura de octubre 2026.
- Fuera del MVP (Should): rótulos de dietas, chequeos médicos, pedidos institucionales (donantes, Dirección, cumpleaños), dieta de acompañante, apoyo alimentario de Trabajo Social. Fuera del sistema: PQD y aprobación de ciclos de minutas.

### Listas de Dinámica (fotos de la lista impresa, 29 nov)
- Estructura: encabezado con logo y título; fila de sección «TRIANGULO: código nombre»; por paciente Cama, Paciente, Área de servicio y Fecha, y la tabla Dieta, Observaciones, Restricciones, Espacio Servicio de Alimentos. Falta ver el archivo digital (supuesto S-28).
- El paciente se identifica por la cama en el censo; la lista no trae historia ni ingreso.
- La dieta es texto libre combinado: lo separado por « / », renglones o espacios es una combinación y se factura la que más vale en la franja. Dos registros (bloques Fecha/Dieta) del mismo paciente se programan y cobran los dos. Los términos se reconocen con equivalencias que Nutrición enseña una vez. NORMAL TODO COCIDO tiene precio propio en el contrato.
- Las observaciones se parten por tiempo de comida; los adicionales del catálogo que aparecen en ellas se cobran; el resto queda como texto para el contratista. Restricciones como texto.
- Nada vía oral no se envía ni se cobra; sus adicionales sí.
- Área de servicio se guarda para consultas; no da prioridad.
- «Espacio Servicio de Alimentos» no entra al MVP (supuesto S-35).
- Corte de la franja: 30 minutos antes del inicio (configurable).
- Un contrato nuevo se registra en el sistema y puede copiar catálogo, precios, franjas e impuestos del anterior.

### Configuración
- Parámetros del contrato (contratos, catálogo, precios, impuestos, horarios de franjas): líder de hotelería. Corte, ventana de dietas, antelación y umbral de peticiones: líder de Nutrición (supuesto S-27). Inactividad de la sesión: Administración TI. Edades de prioridad fijas.

### Fuera de alcance por ahora
- Pedido de soportes al contratista, archivos de soporte, petición urgente, quejas y confirmación de entrega por el piso.

## Decisiones de construcción (paquete B1)
- **D8 · Usuario de sistema (id = 1).** Las semillas y el trabajador necesitan un `creado_por` válido antes de que exista cualquier usuario real. Se reserva el usuario `id = 1` como **usuario de sistema** (inactivo, sin ingreso), creado como primera semilla de `acceso` (tarea T20), antes de cualquier dato que lo referencie. El esquema lo permite: `usuario.creado_por` es FK autorreferida y admite nulo. Alternativa descartada: dejar `creado_por` en NULL en el arranque (pierde trazabilidad). Estado: Aprobado.
- Decisiones D1–D7 de B1 (ingreso mínimo, `version` en `parametro_sistema`, catálogo de permisos, gestor de dependencias `uv`, CI, idempotencia): en la guía del paquete, `docs/guias/paquetes/b1-base-backend.md` (sección 3). Estado: Aprobado.

## Decisiones de construcción (paquete B2)
- Decisiones D1–D5 de B2 (ganchos de periodo y corte, equivalencia de dietas, permiso por tipo de carga, permiso de descarga por clase, `xlrd`): en la guía del paquete, `docs/guias/paquetes/b2-archivos-y-cargas.md` (sección 3). Estado: Aprobado.
- **B2-D6 · Depuración de exportaciones.** Pasados 7 días se borra el **objeto** de S3, nunca la fila de `archivo` (RNF-07); `GET /archivos/{id}` responde 404 por `expira_en`. Un objeto compartido por hash no se borra mientras otra carga o exportación vigente lo use. Estado: Aprobado.
- **B2-D7 · Campos del formulario en la carga.** `carga.campos` (JSON) guarda `mes`, `modo`, etc. para que `aplicar` los entregue al lector. Alternativa descartada: leerlos del trabajo `validar_carga` (los trabajos se depuran). Estado: Aprobado.
- **B2-D8 · Permisos de lectura de cargas.** `cargas.consultar` (nutricion, docencia, hoteleria, contratista) y `cargas.consultar_todas` (hoteleria). El alcance de lectura son los tipos cuyo permiso de carga tiene la persona; sin él, 404; con solo lectura global, 403 al operar. Estado: Aprobado.
- Almacén detrás de un protocolo: [ADR 014](adr/014-almacen-detras-de-un-protocolo.md).

## Decisiones de construcción (paquete P8)
- **P8-D1 · Periodos mezclados en una contingencia (CL-02).** En PC-01, PC-02 y PC-03 la fecha va en cada fila y B2 valida fila por fila después de guardar el archivo, así que el lector no puede rechazar la carga entera. Las filas cuya fecha es de otro periodo (o de uno `cerrando` o `aprobado`, o de ninguno) quedan con la observación `fuera_del_periodo` y el mensaje «Sube por separado lo del … y lo del …»; se aceptan con nota y quedan fuera, y las demás filas se aplican. Alternativas descartadas: rechazar con 400 (exige un paso nuevo en B2 que lea todo el archivo antes de guardarlo) y marcar esas filas como error bloqueante (obliga a editar el archivo para aplicar el resto). Elegida por el supervisor el 9 dic 2026. Estado: Aprobado e Implementado (`cierre/lector.py`, `test_cl02_fechas_de_otro_periodo`).

## Pendiente de decidir
- Supuestos por confirmar con el cliente: `docs/supuestos-por-confirmar.md`.
- Pantallas de Figma que faltan: datos tardíos (mapa de API 12.1) y los cambios del modelo (sección 16).
