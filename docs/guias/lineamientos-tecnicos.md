# Lineamientos técnicos del SGDA

Ubicación en el repositorio: `docs/guias/lineamientos-tecnicos.md`.

Guía y reglas de implementación del MVP del Sistema de Gestión de Dietas y Alimentación (SGDA) del Hospital Militar Central. Es la base común del equipo: si algo de aquí choca con una costumbre personal, manda esta guía. Si algo de aquí no funciona en la práctica, se propone el cambio en un pull request a este archivo y se anota la decisión en un ADR (sección 13).

Documentos relacionados:

- Plan de construcción del MVP (paquetes, reparto y dependencias): https://claude.ai/artifact/1gpUa2yHV8nYrEH8i7fBff
- Guía de documentación: skill de Claude en `.claude/skills/documentacion/`
- Guías de paquetes específicos: `docs/guias/paquetes/`
- Mapa de API: `docs/api/mapa-api.md`
- Modelo de datos (tablas y reglas del negocio): `docs/modelo/modelo-datos.md`
- Supuestos por confirmar con el cliente: `docs/supuestos-por-confirmar.md` (quien implemente algo que dependa de uno, lo deja fácil de cambiar)
- Kit de referencia del prototipo: `docs/prototipo/`

Las palabras **debe** y **nunca** marcan reglas obligatorias; **conviene** marca recomendaciones.

---

## Índice

1. Arquitectura general
2. Lenguajes, herramientas y estructura del repositorio
3. Servidor web (Nginx)
4. Frontend
5. Backend: módulos y capas
6. Comunicación entre módulos
7. Transacciones y concurrencia
8. Trabajos en segundo plano y eventos
9. Base de datos
10. Archivos
11. Seguridad
12. Formato de la API y errores
13. Calidad, pruebas y forma de trabajo
14. Módulo de muestra completo
15. Listas de revisión

---

## 1. Arquitectura general

```
Navegador ──HTTPS──▶ Nginx ──┬── /            → archivos estáticos del build de React
                             └── /api/v1/*    → backend (Gunicorn + trabajadores Uvicorn)
                                                   │
                         proceso trabajador ◀──────┤ (misma base de código, sin HTTP)
                                                   │
                                          MySQL ◀──┴──▶ MinIO (archivos)
```

Principios:

1. **Un solo punto de entrada.** El navegador solo habla con Nginx. Frontend y API comparten dominio: no hay CORS y la sesión va en una cookie segura.
2. **El backend no guarda estado en memoria.** Nada de sesiones, cachés de datos ni contadores en variables globales. Todo estado vive en MySQL o en MinIO. Dos peticiones del mismo usuario pueden caer en procesos distintos.
3. **El servidor es la fuente de verdad.** Toda regla de negocio se valida en el backend (periodo aprobado, alcance de cada rol, corte de la franja, inconsistencias abiertas). El frontend puede avisar antes, pero no decide.
4. **El contrato es el mapa de API.** La API se versiona en `/api/v1` y se documenta con el OpenAPI que genera FastAPI. Un cambio que rompa el contrato se avisa al equipo y se anota en el mapa.
5. **Monolito modular.** Un solo backend desplegable, dividido en módulos por dominio con dependencias en una sola dirección (sección 5).
6. **Ninguna petición hace trabajo pesado.** Lo que tarda va al proceso trabajador y el usuario ve el avance (sección 8).

---

## 2. Lenguajes, herramientas y estructura del repositorio

| Pieza | Elección |
|---|---|
| Frontend | React + Vite, en JavaScript (JSDoc donde ayude). TanStack Query para datos del servidor. CSS Modules con las variables de los tokens de Figma |
| Servidor web | Nginx como proxy inverso |
| Backend | Python, FastAPI, SQLAlchemy 2 (síncrono), Alembic, Pydantic v2, pydantic-settings |
| Servidor de aplicación | Gunicorn con trabajadores Uvicorn |
| Base de datos | MySQL 8 (InnoDB, utf8mb4) |
| Archivos | MinIO (compatible con S3) en la red del hospital |
| Contraseñas | `argon2-cffi` |
| Excel | `openpyxl` (xlsx, con `defusedxml` instalado) y `xlrd` 2.x (xls de Excel 97-2003, como el censo) |
| Entorno | Docker Compose para todos, igual en desarrollo, pruebas y producción |
| Calidad | Python: `ruff` (lint y formato), `pytest`, `import-linter`, `pip-audit`. JavaScript: `eslint`, `prettier`, Vitest, Testing Library, `npm audit`. Repositorio: `gitleaks` |

Las versiones exactas se fijan en `pyproject.toml` / archivo de bloqueo y en `package-lock.json`. Se usa la versión estable con soporte vigente de cada herramienta al iniciar el proyecto.

### Estructura del repositorio

```
sgda/
├── backend/
│   ├── sgda/
│   │   ├── core/                 # configuración, BD, seguridad, errores, eventos, trabajos, exportación
│   │   ├── modulos/
│   │   │   ├── acceso/
│   │   │   ├── auditoria/
│   │   │   ├── archivos/
│   │   │   ├── inicio/
│   │   │   ├── cargas/
│   │   │   ├── parametros/
│   │   │   ├── programacion/
│   │   │   ├── convenios/
│   │   │   ├── peticiones/
│   │   │   ├── consumos_medicos/
│   │   │   ├── envios/
│   │   │   ├── cierre/
│   │   │   ├── liquidacion/
│   │   │   └── reportes/
│   │   ├── main.py               # aplicación HTTP (la arranca Gunicorn)
│   │   └── trabajador.py         # proceso de segundo plano (sin HTTP)
│   ├── migraciones/              # Alembic, un solo historial
│   ├── semillas/                 # datos semilla iguales a los del prototipo
│   ├── pruebas/
│   ├── pyproject.toml
│   └── .importlinter
├── frontend/
│   ├── src/
│   │   ├── api/                  # cliente HTTP y configuración de TanStack Query
│   │   ├── tokens/               # variables CSS exportadas de Figma
│   │   ├── components/ui/        # los 20 componentes del sistema de diseño
│   │   ├── components/layout/    # cabecera, menú, pestañas, migas, ayuda
│   │   ├── features/<modulo>/    # páginas y componentes de cada módulo
│   │   ├── rutas/                # rutas y protección por rol
│   │   └── main.jsx
│   └── package.json
├── docs/
│   ├── guias/
│   │   ├── lineamientos-tecnicos.md   # este archivo
│   │   └── paquetes/                  # guías de paquetes específicos (p. ej. p3-programacion.md)
│   ├── adr/                      # decisiones de arquitectura
│   ├── api/                      # mapa de API
│   └── prototipo/                # kit de referencia por paquete
└── infra/
    ├── nginx/
    ├── docker-compose.yml
    └── secretos.ejemplo/         # nombres de los secretos, nunca sus valores
```

---

## 3. Servidor web (Nginx)

### Reglas

- TLS 1.3 obligatorio; HTTP redirige a HTTPS; HSTS activo.
- Archivos del build con hash en el nombre (`/assets/…`): `Cache-Control: public, max-age=31536000, immutable`.
- `index.html`: `Cache-Control: no-cache`, para que cada versión nueva llegue en la siguiente carga.
- Toda ruta que no sea un archivo ni `/api` devuelve `index.html` (rutas de la aplicación).
- Encabezados de seguridad en todas las respuestas: CSP estricta, `X-Content-Type-Options: nosniff`, `Referrer-Policy: same-origin` y `frame-ancestors 'none'` (dentro de la CSP).
- Tamaño máximo del cuerpo: 20 MB (cargas). Límite de peticiones en `/auth/login` y `/auth/recuperar-contrasena`.
- Tiempo de espera hacia el backend: 60 s. Ninguna petición debería acercarse: lo pesado va al trabajador.
- Compresión gzip (y brotli si la imagen de Nginx trae el módulo) para JavaScript, CSS, HTML, JSON y SVG. No se comprimen xlsx, pdf ni imágenes.
- El registro de accesos guarda la ruta **sin parámetros** (`$uri`, no `$request_uri`), para no dejar nombres ni documentos en los registros.

### Configuración de referencia

```nginx
# En el bloque http
limit_req_zone $binary_remote_addr zone=acceso:10m rate=10r/m;
log_format sgda '$remote_addr [$time_local] "$request_method $uri" $status $body_bytes_sent $request_time';

server {
    listen 443 ssl;
    http2 on;
    server_name sgda.hospital.local;
    ssl_protocols TLSv1.3;
    access_log /var/log/nginx/sgda.log sgda;

    client_max_body_size 20m;
    gzip on;
    gzip_types text/css application/javascript application/json image/svg+xml;

    root /usr/share/nginx/html;
    include /etc/nginx/seguridad.conf;   # ver abajo

    location /assets/ {
        include /etc/nginx/seguridad.conf;
        add_header Cache-Control "public, max-age=31536000, immutable";
    }

    location = /index.html {
        include /etc/nginx/seguridad.conf;
        add_header Cache-Control "no-cache";
    }

    location = /api/v1/auth/login {
        limit_req zone=acceso burst=5 nodelay;
        proxy_pass http://backend:8000;
        include /etc/nginx/proxy.conf;
    }

    location /api/ {
        proxy_pass http://backend:8000;
        include /etc/nginx/proxy.conf;    # encabezados X-Forwarded-*, proxy_read_timeout 60s
    }

    location / {
        try_files $uri /index.html;
    }
}
```

```nginx
# seguridad.conf
add_header Strict-Transport-Security "max-age=31536000" always;
add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'" always;
add_header X-Content-Type-Options "nosniff" always;
add_header Referrer-Policy "same-origin" always;
```

> Ojo: en Nginx, un `add_header` dentro de un `location` **reemplaza** los del `server`. Por eso cada `location` que agrega encabezados vuelve a incluir `seguridad.conf`.
>
> Si alguna librería necesita estilos en línea, se permite solo en `style-src`, nunca `unsafe-inline` en `script-src`.

---

## 4. Frontend

### 4.1 Estructura y responsables

- `src/components/ui/` y `src/components/layout/` son de F1. Nadie más crea componentes base: si falta uno, se pide a F1.
- Cada paquete trabaja en `src/features/<modulo>/` con sus páginas, sus componentes propios y sus consultas.
- Las pantallas compartidas (sección "Trabajo repetido entre roles" del plan) se hacen una vez en la carpeta del módulo dueño y reciben por propiedades el alcance, las columnas y las acciones de cada rol. Los demás las montan en su ruta sin copiarlas.
- Las rutas llevan el rol como prefijo: `/nutricion/…`, `/enfermeria/…`, `/contratista/…`, `/hoteleria/…`, `/docencia/…`, `/admin/…`. Una ruta solo se registra para los roles que la pueden ver.

### 4.2 Reglas de interfaz

- Solo componentes, tokens y estilos del sistema de diseño. Nunca colores, tamaños ni espaciados sueltos.
- Los textos son los del prototipo y su glosario (ver la ficha de cada pantalla en `docs/prototipo/`).
- Dos tamaños de referencia: escritorio (1440 px) y móvil (390 px, el mínimo de RNF-11). Se diseña con `@media` sobre los tokens, no con medidas fijas.
- Accesibilidad WCAG 2.2 AA: foco visible (variante Foco de cada componente), etiquetas en todos los campos, navegación con teclado, `Esc` cierra diálogos y hojas.
- Toda pantalla contempla sus estados: cargando, vacío, error, sin permiso y periodo aprobado.
- Toda acción que cambia datos muestra su resultado con la Notificación del sistema; las irreversibles pasan antes por el Diálogo de confirmación.

### 4.3 Datos del servidor: cliente HTTP y TanStack Query

- **Ningún componente usa `fetch` directamente.** Todo pasa por `src/api/cliente.js`.
- El cliente:
  - antepone `/api/v1` y envía la cookie (`credentials: 'same-origin'`);
  - pone el token CSRF en toda petición que no sea GET;
  - pone la `Idempotency-Key` que le pasen en las acciones (sección 7.4);
  - traduce los errores: 401 lleva al ingreso, 403 muestra "no tienes permiso", 409 devuelve el mensaje del conflicto, 400 devuelve los errores por campo.
- Los datos del servidor se manejan solo con TanStack Query. Ningún componente guarda su propia copia de datos del servidor en `useState`.
- Claves de consulta: `[módulo, recurso, filtros]`, por ejemplo `['peticiones', 'lista', { desde, hasta, estado }]`.
- Después de guardar, se invalidan las claves afectadas para que la lista se actualice.
- Consulta periódica solo donde se acordó: avisos (`/notificaciones`) cada 20 a 30 s (`refetchInterval`) y al volver a la pestaña.

```js
// src/api/cliente.js
const BASE = '/api/v1';

export class ErrorApi extends Error {
  constructor(estado, cuerpo) {
    super(cuerpo?.error?.mensaje ?? 'No se pudo completar la acción');
    this.estado = estado;
    this.codigo = cuerpo?.error?.codigo;
    this.campos = cuerpo?.error?.campos ?? {};
  }
}

function leerCookie(nombre) {
  return document.cookie.split('; ').find((c) => c.startsWith(`${nombre}=`))?.split('=')[1];
}

export async function api(ruta, { metodo = 'GET', cuerpo, claveIdempotencia } = {}) {
  const encabezados = { Accept: 'application/json' };
  if (cuerpo !== undefined) encabezados['Content-Type'] = 'application/json';
  if (metodo !== 'GET') encabezados['X-CSRF-Token'] = leerCookie('sgda_csrf');
  if (claveIdempotencia) encabezados['Idempotency-Key'] = claveIdempotencia;

  const respuesta = await fetch(`${BASE}${ruta}`, {
    method: metodo,
    headers: encabezados,
    credentials: 'same-origin',
    body: cuerpo !== undefined ? JSON.stringify(cuerpo) : undefined,
  });

  if (respuesta.status === 401) {
    window.location.assign('/ingreso');
    return new Promise(() => {});
  }
  if (respuesta.status === 204 || respuesta.status === 304) return null;

  const datos = await respuesta.json().catch(() => null);
  if (!respuesta.ok) throw new ErrorApi(respuesta.status, datos);
  return datos;
}
```

```js
// src/api/consultas.js
import { QueryClient } from '@tanstack/react-query';

export const clienteConsultas = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      retry: (intentos, error) => !(error?.estado >= 400 && error?.estado < 500) && intentos < 1,
    },
    mutations: { retry: false },
  },
});
```

### 4.4 Seguridad en el navegador

- **Nunca `dangerouslySetInnerHTML`.** Todo texto se muestra como texto; casi todo lo que se muestra lo escribieron usuarios.
- **Nunca guardar la sesión ni datos de pacientes en `localStorage` o `sessionStorage`.** Solo preferencias sin datos personales (un filtro recordado).
- **Nunca poner datos de pacientes en la URL.** Las rutas usan identificadores internos (`/enfermeria/dietas/5821`), no nombres, documentos ni dietas.

### 4.5 Kit del prototipo

F1 entrega en `docs/prototipo/<paquete>/` una ficha por pantalla con imágenes de escritorio y móvil, enlace al marco de Figma, ruta, endpoints, componentes, textos exactos, datos de ejemplo, estados y navegación. Reglas:

1. Figma es la fuente de verdad del diseño; la ficha es el resumen para trabajar.
2. No se copian píxeles: se respetan estructura, textos, estados y flujo; el aspecto lo dan los componentes.
3. No se exporta código desde Figma.
4. Si por tiempo una pantalla se simplifica, se anota en "Diferencias con el prototipo" de su ficha.

---

## 5. Backend: módulos y capas

### 5.1 Módulos y niveles

Un módulo solo puede depender de módulos de **niveles inferiores**; nunca de uno de su mismo nivel ni de uno superior. Así no hay ciclos.

| Nivel | Módulo | Qué hace | Tablas que posee | Expuesto en la API | Paquete |
|---|---|---|---|---|---|
| 0 | `core` | Configuración, sesión de BD y transacciones, seguridad, errores, paginación, eventos, trabajos, idempotencia, exportación | PARAMETRO_SISTEMA, EVENTO_PENDIENTE, TRABAJO, CLAVE_IDEMPOTENCIA, LATIDO_TRABAJADOR, TAREA_PROGRAMADA | `/salud`, `/trabajos/{id}`, `/configuracion*` | B1 |
| 1 | `auditoria` | Bitácora inalterable de toda escritura y de eventos de seguridad | Bitácora | No (sí con RF-33) | B1 |
| 1 | `acceso` | Usuarios, roles, permisos, sesiones, recuperación, Mi cuenta | USUARIO, ROL, PERMISO, ROL_PERMISO, USUARIO_PERMISO, CAMBIO_USUARIO, ENLACE_RECUPERACION, CONTRASENA_ANTERIOR, sesiones | `/auth/*`, `/cuenta*`, `/usuarios*`, `/roles*` | P1 |
| 1 | `archivos` | Guardar y entregar archivos de MinIO con permiso (cargas y exportaciones; no hay soportes) | ARCHIVO | `/archivos/{id}` | B2 |
| 1 | `inicio` | `/panel` y `/notificaciones`: recorre los proveedores de resumen y de avisos registrados por cada módulo | Ninguna | `/panel`, `/notificaciones` | F1 |
| 2 | `cargas` | Flujo común de cargas; no conoce ningún formato | CARGA, CARGA_ARCHIVO, CARGA_ALCANCE, FILA_CARGA, OBSERVACION_CARGA | `/cargas*` | B2 |
| 2 | `parametros` | Contrato y presupuesto por vigencia, catálogo con código y costos por franja, incrementos de precio, impuestos, franjas (pacientes, médicos e intermedias) con horarios (hotelería) y reglas de corte y ventana (Nutrición), periodos y su estado | CONTRATO, VIGENCIA_PRESUPUESTAL, MENU_DIETA, COSTO, INCREMENTO_PRECIO, IMPUESTO, MENU_FRANJA, FRANJA, HORARIO_FRANJA, REGLA_FRANJA, PERIODO, CAMBIO_PERIODO | `/contrato`, `/contratos`, `/menus-dietas*`, `/incrementos-precio*`, `/impuestos`, `/franjas*`, `/periodos` (listar y abrir) | P2 |
| 3 | `programacion` | Lugares y secciones, especialidades, áreas de servicio, prioridad, pacientes, censo, versiones con corte, dietas y observaciones; lectores de Dinámica (con equivalencias de textos) y censo | AREA, SERVICIO, SECCION, CAMA, ESPECIALIDAD, AREA_SERVICIO, EQUIVALENCIA_TEXTO, CRITERIO_PRIORIDAD, CAMBIO_PRIORIDAD, PACIENTE, REGISTRO_CENSO, VERSION_PROGRAMACION, VERSION_CARGA, DIETA_PROGRAMADA, OBSERVACION_DIETA | `/programacion*`, `/versiones-programacion*`, `/dietas-programadas*`, `/servicios`, `/secciones*`, `/criterios-prioridad*`, `/equivalencias*`, `/pacientes*` | P3 |
| 3 | `convenios` | Médicos y convenios por mes (cupos por comida, fechas especiales, tipo de menú, especialidad); lector de los dos Excel de Docencia | MEDICO, SERVICIO_MEDICO, CONVENIO, CUPO_COMIDA, FECHA_ESPECIAL, FESTIVO, CAMBIO_CONVENIO | `/convenios*`, `/servicios-medicos`, `/festivos` | P6 |
| 4 | `peticiones` | Peticiones extra (adicionales y dieta adicional, hora de entrega, límites) | PETICION_EXTRA | `/peticiones-extra*` | P4 |
| 4 | `consumos_medicos` | Marcaciones y comidas de médicos; lector del biométrico | MARCACION, COMIDA_MEDICO, CAMBIO_COMIDA | `/medicos*`, `/comidas-medicos*`, `/marcaciones` | P7 |
| 5 | `envios` | Despacho: envíos por sección o individuales, marcas de no elaborada y no entregada | ENVIO | `/envios*`, `/marcas-entrega` | P5 |
| 6 | `cierre` | Cerrar (automático o manual), cruzar, novedades operativas y de cierre con destinos, ajustes, aprobar, registros del periodo; lector de contingencia | NOVEDAD, NOVEDAD_DESTINO, SEGUIMIENTO_NOVEDAD, AJUSTE, AJUSTE_DETALLE | `/periodos/{id}`, `/cerrar`, `/aprobar`, `/registros*`, `/novedades*`, `/ajustes*` | P8, P9 |
| 7 | `liquidacion` | Servicios prestados, liquidación por rango y fotos provisional y final | SERVICIO_PRESTADO, LIQUIDACION, LIQUIDACION_RESUMEN | `/liquidacion*`, `/periodos/{id}/liquidacion*`, `/servicios-prestados` | P10 |
| 7 | `reportes` | Desempeño, consumo, presupuesto y reportes guardados como datos | REPORTE | `/reportes*` | P11 |

Notas:

- `PERIODO` vive en `parametros` (nivel 2) porque casi todos necesitan saber si una fecha está en un periodo aprobado. `cierre` cambia su estado llamando al servicio de `parametros`.
- `/busqueda` no existe: el prototipo no tiene buscador global; cada lista filtra con su parámetro `q`.

### 5.2 Archivos de un módulo

```
sgda/modulos/<modulo>/
├── api.py          # rutas: traduce HTTP ↔ servicio. Sin lógica de negocio
├── servicio.py     # casos de uso, permisos, transacciones; y funciones públicas para otros módulos
├── repositorio.py  # consultas y escrituras con SQLAlchemy
├── modelos.py      # tablas (SQLAlchemy)
├── esquemas.py     # entrada y salida de la API (Pydantic)
├── dominio.py      # reglas puras, sin framework ni base de datos
├── manejadores.py  # (opcional) manejadores de eventos y trabajos
├── lector.py       # (opcional) lector de su formato de carga
└── resumen.py      # (opcional) proveedor de resumen para /panel
```

| Capa | Puede usar | No puede |
|---|---|---|
| `api.py` | `servicio.py`, `esquemas.py`, dependencias de `core` | Tocar la base de datos, tener reglas de negocio |
| `servicio.py` | Todo lo de su módulo, servicios públicos de módulos inferiores, `auditoria`, `core` | Importar `api.py` |
| `repositorio.py` | `modelos.py`, `core.db` | Llamar servicios, revisar permisos |
| `dominio.py` | Solo Python y sus propios tipos | Importar SQLAlchemy, FastAPI o la base de datos |

### 5.3 Reglas de acoplamiento

1. **De otro módulo solo se importa su servicio público:** `from sgda.modulos.programacion import servicio as programacion`. Nunca sus modelos, repositorio, esquemas ni API.
2. **Funciones públicas y privadas.** En `servicio.py`, las funciones que empiezan con `_` son internas. Las demás son el contrato del módulo con los otros módulos; cambiarlas se avisa como un cambio de API.
3. **Cada tabla tiene un solo módulo que escribe en ella.** Los demás leen o piden cambios a través de su servicio. Ejemplo: `envios` no marca dietas como enviadas; llama a `programacion.marcar_enviadas()`.
4. **Solo hacia abajo.** Lo que tiene que fluir hacia un módulo superior se avisa con un evento (sección 6).
5. **Registro en vez de importación.** `cargas` no importa lectores e `inicio` no importa resúmenes: cada módulo registra el suyo al arrancar.
6. **Nadie arranca nada al importarse.** Ningún módulo inicia bucles, hilos ni tareas al importarse ni en el arranque de FastAPI (`lifespan`).
7. **Las claves foráneas entre módulos sí existen en la base de datos** (integridad), aunque el código no cruce los módulos.

Las reglas 1 y 4 las verifica `import-linter` en la integración continua. Un import que las rompa falla la construcción.

```ini
# backend/.importlinter
[importlinter]
root_package = sgda

[importlinter:contract:niveles]
name = Los módulos solo dependen de niveles inferiores
type = layers
layers =
    sgda.modulos.liquidacion | sgda.modulos.reportes
    sgda.modulos.cierre
    sgda.modulos.envios
    sgda.modulos.peticiones | sgda.modulos.consumos_medicos
    sgda.modulos.programacion | sgda.modulos.convenios
    sgda.modulos.cargas | sgda.modulos.parametros
    sgda.modulos.auditoria | sgda.modulos.acceso | sgda.modulos.archivos | sgda.modulos.inicio
    sgda.core

[importlinter:contract:internos-programacion]
name = Nadie fuera de programacion usa sus partes internas
type = forbidden
source_modules =
    sgda.modulos.peticiones
    sgda.modulos.envios
    sgda.modulos.cierre
    sgda.modulos.liquidacion
    sgda.modulos.reportes
forbidden_modules =
    sgda.modulos.programacion.modelos
    sgda.modulos.programacion.repositorio
    sgda.modulos.programacion.api
    sgda.modulos.programacion.esquemas
# B1 agrega un contrato "internos-<modulo>" igual para cada módulo.
```

> El separador `|` (módulos hermanos independientes) depende de la versión de `import-linter`; B1 lo verifica al configurar.

### 5.4 Registro de lectores y de resúmenes

```python
# sgda/modulos/cargas/servicio.py (interfaz que define cargas)
from typing import Protocol, Iterable

class Lector(Protocol):
    tipo: str                                   # "dinamica", "convenios", "biometrico", "contingencia"
    def leer(self, ruta_archivo: str) -> Iterable[dict]: ...           # filas crudas
    def validar(self, db, fila: dict) -> list["Observacion"]: ...      # errores y sugerencias por campo
    def aplicar(self, db, fila_carga) -> None: ...                     # crea los registros con los servicios del dueño

_lectores: dict[str, Lector] = {}

def registrar_lector(lector: Lector) -> None:
    _lectores[lector.tipo] = lector
```

```python
# sgda/modulos/consumos_medicos/lector.py
from sgda.modulos.cargas import servicio as cargas

class LectorBiometrico:
    tipo = "biometrico"
    def leer(self, ruta_archivo): ...
    def validar(self, db, fila): ...
    def aplicar(self, db, fila_carga): ...

cargas.registrar_lector(LectorBiometrico())
```

`main.py` y `trabajador.py` importan los `lector.py`, `resumen.py` y `manejadores.py` de cada módulo para que queden registrados. Con `inicio` es igual: cada `resumen.py` llama a `inicio.registrar_resumen(rol, funcion)`.

---

## 6. Comunicación entre módulos

Hay tres mecanismos. Se elige según lo que el usuario necesita **en ese momento**:

| Mecanismo | Cuándo | Cómo |
|---|---|---|
| **Llamada síncrona** al servicio público, en la misma transacción | El usuario necesita el resultado en la respuesta, o todo debe guardarse junto o nada | `programacion.marcar_enviadas(db, …)` |
| **Evento asíncrono** después de confirmar | Efectos que pueden esperar unos segundos | `eventos.publicar(db, "ajuste_registrado", {...})`; el trabajador lo entrega a quien lo escucha |
| **Trabajo en segundo plano** | Tareas pesadas que el usuario lanza y cuyo avance quiere ver | `trabajos.encolar(db, "validar_carga", {...})` |

### Casos definidos

| Caso | Mecanismo |
|---|---|
| Iniciar sesión y revisar permisos | Síncrono |
| Desactivar una cuenta y cerrar sus sesiones | Síncrono, misma transacción |
| Registrar en la bitácora | Síncrono, misma transacción (si falla, no se guarda la operación) |
| Validar que la fecha no esté en un periodo aprobado | Síncrono, dentro del bloqueo |
| Registrar una petición extra | Síncrono; el contratista la ve en su siguiente consulta |
| Avisos de todos los roles (contratista y novedades) | Síncrono por consulta periódica (`/notificaciones?desde=`, módulo `inicio`) |
| Marcar como "vista" una versión o petición | Síncrono, en la tabla del dueño (`programacion.marcar_vista()`, `peticiones.marcar_vista()`) |
| Confirmar un envío (por sección o individual) | Síncrono, misma transacción con `programacion` y `peticiones` |
| Marcar no elaborada o no entregada | Síncrono en el dueño del elemento + evento `entrega_marcada` (crea la novedad) |
| Novedades operativas | Evento: `cierre` escucha `peticion_registrada`, `entrega_marcada` y `limite_envio_pasado` |
| Datos tardíos en un periodo en revisión | Evento `datos_tardios_incluidos` → trabajo `revisar_periodo` de `cierre` (crea y cierra novedades) |
| Versión definitiva al corte, cierre automático del periodo | Tarea programada del trabajador |
| Publicar o retirar una versión | Síncrono con bloqueo |
| Registrar o editar una comida de médico | Síncrono (el aviso de convenio sale antes de guardar) |
| Crear o editar un convenio | Síncrono + evento `convenio_actualizado` (revalidar alertas de comidas) |
| Validar una carga | Trabajo |
| Aplicar una carga grande | Trabajo + evento `carga_aplicada` |
| Cerrar un periodo | Síncrono para marcar "cerrando" + trabajo para el cruce |
| Resolver una novedad con ajuste | Síncrono + evento `ajuste_registrado` |
| Registrar lo servido para la liquidación | Evento (escucha `envio_confirmado`, `entrega_marcada`, `novedad_resuelta`, `comida_registrada`, `comida_modificada`, `carga_aplicada`, `convenio_actualizado`, `ajuste_registrado`) |
| Aprobar el cierre | Síncrono para verificar y bloquear + evento `periodo_aprobado` |
| Liquidación final | Evento (escucha `periodo_aprobado`) |
| Exportar una lista corta | Síncrono |
| Exportar la liquidación o historiales grandes | Trabajo |
| Correo de recuperación o de cuenta creada | Evento |
| Reportes de desempeño | Síncrono (consulta); se guardan al aprobar si llegan a ser lentos |

### Reglas de eventos

1. Nombre en pasado, en el idioma del dominio: `ajuste_registrado`, `periodo_aprobado`.
2. Solo llevan identificadores, nunca datos personales.
3. Se guardan en la tabla de eventos pendientes **en la misma transacción** que los causó: si la operación se revierte, el evento también; si se confirma, el evento nunca se pierde.
4. Todo manejador es **idempotente**: recibir el mismo evento dos veces no produce efecto doble.
5. Ningún flujo que el usuario esté haciendo depende de un evento. Si lo necesita ya, es síncrono.

```python
# sgda/modulos/liquidacion/manejadores.py
from sgda.core import eventos

@eventos.al("ajuste_registrado")
def recalcular_por_ajuste(db, datos: dict) -> None:
    from sgda.modulos.liquidacion import servicio
    servicio.recalcular_provisional(db, periodo_id=datos["periodo_id"])  # idempotente: recalcula todo el periodo
```

---

## 7. Transacciones y concurrencia

### 7.1 Despliegue

- Gunicorn es el proceso supervisor; arranca unos 4 trabajadores Uvicorn, cada uno con el backend completo.
- Los endpoints son `def` (síncronos). FastAPI los ejecuta en un grupo de hilos. Nunca `async def` con código bloqueante.
- Procesos × tamaño del grupo de conexiones (más el trabajador) debe quedar por debajo de `max_connections` de MySQL.
- `pool_pre_ping=True` y `pool_recycle` menor que el `wait_timeout` de MySQL.

### 7.2 Transacciones

1. **Una transacción por caso de uso**, abierta y cerrada por `core`. Ningún módulo llama `commit()` ni `rollback()` a mano.
2. Las funciones de `servicio.py` que llama `api.py` se marcan con `@caso_de_uso`: abren la transacción, la confirman **antes** de responder y reintentan una vez si MySQL reporta un deadlock.
3. Las funciones públicas que llaman otros módulos **no** abren transacción: corren dentro de la del caso de uso que las llamó.
4. Transacciones cortas: nunca se espera al usuario, a un archivo ni a otro sistema con una transacción abierta.
5. La dependencia `usuario_actual` (que lee la sesión) usa su propia sesión de base de datos corta, para que la del caso de uso llegue sin transacción abierta.
6. Comprobar el periodo de la fecha (`parametros.exigir_periodo_abierto`, o `parametros.exigir_periodo_para_carga` en las cargas y en la publicación de una versión tardía, que también admite `en_revision`) toma un bloqueo compartido (`FOR SHARE`) sobre el periodo. Cerrar y aprobar toman `FOR UPDATE`. Así una escritura y un cambio de estado del mismo periodo nunca se cruzan.

```python
# sgda/core/db.py
from functools import wraps
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker
from sgda.core.config import ajustes

class Base(DeclarativeBase):
    pass

motor = create_engine(ajustes.url_bd, pool_size=10, max_overflow=5, pool_pre_ping=True, pool_recycle=280)
FabricaSesion = sessionmaker(motor, expire_on_commit=False)

def sesion_bd():
    """Dependencia de FastAPI: entrega una sesión y la cierra al final."""
    with FabricaSesion() as db:
        yield db

def _es_deadlock(error: OperationalError) -> bool:
    return getattr(error.orig, "args", [None])[0] == 1213

def caso_de_uso(funcion):
    """Abre la transacción, la confirma antes de responder y reintenta una vez ante deadlock."""
    @wraps(funcion)
    def envoltura(db: Session, *args, **kwargs):
        for intento in (1, 2):
            try:
                with db.begin():
                    return funcion(db, *args, **kwargs)
            except OperationalError as error:
                if intento == 1 and _es_deadlock(error):
                    continue
                raise
    return envoltura
```

### 7.3 Bloqueo optimista (ediciones)

- Toda tabla editable desde un formulario tiene la columna `version` (convenios, comidas de médicos, menús, costos, usuarios…).
- Si dos personas guardan sobre la misma versión, la segunda recibe **409** con "Otra persona cambió este registro; recarga para ver sus cambios". Nada se sobrescribe en silencio.

```python
class Convenio(Base):
    __tablename__ = "convenio"
    id: Mapped[int] = mapped_column(primary_key=True)
    # …
    version: Mapped[int] = mapped_column(nullable=False, default=1)
    __mapper_args__ = {"version_id_col": version}
# SQLAlchemy lanza StaleDataError si la versión cambió; core la traduce a 409.
```

### 7.4 Bloqueo pesimista (cambios de estado)

Se usa `SELECT … FOR UPDATE` en: publicar o retirar una versión, aplicar una carga, confirmar un envío, cerrar o aprobar un periodo y resolver una novedad.

Reglas:

1. **Bloquear primero, validar después.** El estado que el usuario vio puede haber cambiado; las reglas se revisan sobre la fila ya bloqueada.
2. **Orden fijo de bloqueo:** periodo → versión → envío → registros. Evita casi todos los deadlocks.
3. **Bloquear solo por clave primaria o índice único.** Un `FOR UPDATE` sin índice puede bloquear media tabla.
4. **`innodb_lock_wait_timeout` de unos 5 s.** Si algo espera más, es un error de diseño.
5. **Nunca fallar en silencio.** Si la acción ya no aplica, 409 con quién, qué y cuándo: "Este piso ya fue confirmado por J. Ríos a las 12:48."
6. **Restricción única como red de seguridad** (por ejemplo, un envío por versión, servicio y franja). Su error se traduce al mismo 409.
7. **Idempotencia.** Las acciones (POST que no crean un recurso nuevo por formulario: confirmar, publicar, aprobar, aplicar, resolver) aceptan `Idempotency-Key`. Si llega repetida del mismo usuario, se devuelve **la misma respuesta exitosa** de la primera vez, no un error. El frontend genera la clave al abrir el diálogo y la reutiliza si reintenta.

```python
from sqlalchemy import select

def bloquear_version(db, version_id: int) -> VersionProgramacion:
    return db.execute(
        select(VersionProgramacion).where(VersionProgramacion.id == version_id).with_for_update()
    ).scalar_one()
```

### 7.5 Bloqueos retenidos demasiado tiempo

- La transacción vive solo dentro del caso de uso (siempre termina en commit o rollback).
- El tiempo máximo de Gunicorn corta un trabajador colgado; al cerrarse su conexión, MySQL revierte y libera los bloqueos.
- `wait_timeout` de MySQL cierra conexiones abandonadas.
- El trabajador revisa cada minuto `information_schema.innodb_trx`: alerta si una transacción pasa de 10 s y corta la conexión (`KILL`) si pasa de 60 s.

### 7.6 Bloqueo lógico para tareas largas

Las tareas que tardan (cruce del cierre, aplicar una carga grande) **no** retienen `FOR UPDATE`:

1. Transacción corta con bloqueo: el estado pasa a "cerrando" o "aplicando", con dueño y vencimiento. Se confirma de inmediato.
2. Mientras dure, cualquier acción incompatible recibe 409: "El periodo se está cerrando; espera a que termine". La pantalla muestra el avance.
3. El trabajo procesa en lotes con transacciones cortas.
4. Una transacción corta final deja el estado definitivo.
5. Si el trabajador muere, el vencimiento permite retomarlo; el estado nunca queda trabado.

---

## 8. Trabajos en segundo plano y eventos

### 8.1 Quién ejecuta los trabajos

- Los trabajadores Uvicorn **solo encolan** (`trabajos.encolar(...)` inserta una fila).
- **Solo el proceso trabajador ejecuta.** Es el mismo código con otro punto de entrada; nadie más llama a `ciclo()`.

```python
# sgda/trabajador.py
from sgda.core.trabajos import registrar_manejadores, ciclo

def main() -> None:
    registrar_manejadores()   # importa los manejadores, lectores y resúmenes de cada módulo
    ciclo()                   # tomar → ejecutar → renovar préstamo → repetir

if __name__ == "__main__":
    main()
```

```yaml
# infra/docker-compose.yml (extracto)
services:
  backend:
    image: sgda-backend
    command: gunicorn sgda.main:app -k uvicorn.workers.UvicornWorker -w 4 -b 0.0.0.0:8000 --timeout 90
    secrets: [bd_aplicacion, minio_clave, clave_sesion]
  trabajador:
    image: sgda-backend
    command: python -m sgda.trabajador
    restart: unless-stopped
    secrets: [bd_aplicacion, minio_clave, correo_saliente]
```

### 8.2 Tabla de trabajos y préstamo

Cada trabajo tiene: tipo, datos (solo identificadores), estado (`pendiente`, `en_proceso`, `terminado`, `fallido`), intentos, `disponible_desde`, `tomado_por`, `vence_en`, `punto_control` y último error.

- Se toma con `SELECT … FOR UPDATE SKIP LOCKED`: dos trabajadores nunca toman el mismo, y ninguno espera.
- También se toman trabajos `en_proceso` cuyo préstamo venció (su trabajador murió).
- El préstamo dura unos 2 minutos y el trabajador lo **renueva** al terminar cada lote o cada 30 s, con una actualización condicionada a seguir siendo el dueño. Si la renovación no actualiza ninguna fila, perdió el trabajo y se detiene.
- Fallos: reintento con espera creciente; al llegar al máximo de intentos queda `fallido` para revisión, con lo que alcanzó a hacer.

```python
from sqlalchemy import select, update, or_, and_

def tomar(db, yo: str):
    with db.begin():
        trabajo = db.execute(
            select(Trabajo)
            .where(Trabajo.disponible_desde <= ahora())
            .where(or_(Trabajo.estado == "pendiente",
                       and_(Trabajo.estado == "en_proceso", Trabajo.vence_en < ahora())))
            .order_by(Trabajo.id)
            .limit(1)
            .with_for_update(skip_locked=True)
        ).scalar_one_or_none()
        if trabajo:
            trabajo.estado, trabajo.tomado_por = "en_proceso", yo
            trabajo.vence_en = ahora() + PRESTAMO
            trabajo.intentos += 1
        return trabajo

def renovar(db, trabajo_id: int, yo: str) -> None:
    with db.begin():
        filas = db.execute(
            update(Trabajo)
            .where(Trabajo.id == trabajo_id, Trabajo.tomado_por == yo)
            .values(vence_en=ahora() + PRESTAMO)
        ).rowcount
    if filas == 0:
        raise PrestamoPerdido(trabajo_id)
```

### 8.3 Trabajos reiniciables o reanudables

Todo trabajo debe ser de uno de estos dos tipos:

- **Reiniciable desde cero sin efecto doble.** Ejemplos: el cruce del cierre (una novedad es única por periodo, tipo y registro) y la liquidación (se recalcula entera).
- **Reanudable con punto de control.** El punto de control se guarda **en la misma transacción** que el lote. Al retomarse, sigue desde ahí; los lotes ya guardados se conservan.

```python
def aplicar_carga(db, trabajo, yo: str) -> None:
    while True:
        with db.begin():
            filas = repositorio.filas_validas(db, trabajo.datos["carga_id"],
                                              despues_de=trabajo.punto_control, limite=500)
            if not filas:
                break
            for fila in filas:
                lector.aplicar(db, fila)
                fila.estado = "incluida"
            db.execute(update(Trabajo).where(Trabajo.id == trabajo.id)
                       .values(punto_control=filas[-1].id))
            trabajo.punto_control = filas[-1].id
        renovar(db, trabajo.id, yo)
    with db.begin():
        marcar_carga_aplicada(db, trabajo.datos["carga_id"])          # termina el bloqueo lógico
        eventos.publicar(db, "carga_aplicada", {"carga_id": trabajo.datos["carga_id"]})
```

### 8.4 Vigilancia del trabajador

- Docker Compose lo reinicia si se cae (`restart: unless-stopped`).
- Escribe un **latido** en la base cada pocos segundos.
- `GET /api/v1/salud` informa: latido reciente, trabajos pendientes, antigüedad del más viejo y trabajos fallidos. Si el latido tiene más de un minuto o los pendientes se acumulan, se dispara la alerta de RNF-16.

---

## 9. Base de datos

### 9.1 Convenciones

| Tema | Regla |
|---|---|
| Motor | MySQL 8, InnoDB, `utf8mb4` |
| Nombres | `snake_case`, tablas en singular con los nombres del modelo (`dieta_programada`), clave primaria `id`, claves foráneas `<tabla>_id` |
| Instantes | `DATETIME(6)` en **UTC** (`registrada_en`, `confirmado_en`); se muestran en hora de Bogotá |
| Fechas de servicio | `DATE` en fecha **local** de Bogotá (`fecha` de una dieta, de un envío) |
| Dinero | Precios unitarios `DECIMAL(14,5)`, valores y totales `DECIMAL(16,5)`; nunca `FLOAT`. En Python, `Decimal`. Se redondea a pesos solo el total que se presenta, nunca por línea |
| Estados | `VARCHAR` con restricción `CHECK` de los valores permitidos |
| Edición | Tablas editables con `version`; todas con `creado_en` y `creado_por` |
| Borrado | **Nunca DELETE** en datos del negocio (RNF-07): vigencias con `desde`/`hasta`, cuentas desactivadas, correcciones con valor anterior. Excepción: tablas técnicas (sesiones vencidas, claves de idempotencia viejas, trabajos terminados) se depuran |
| Bitácora | Solo inserción; el usuario de la aplicación no tiene `UPDATE` ni `DELETE` sobre ella |

### 9.2 Migraciones

- El esquema solo cambia con migraciones de Alembic. Nadie toca la base a mano.
- Un solo historial en `backend/migraciones/`. Antes de crear una migración se trae lo último de `main`; la integración continua falla si hay más de una cabeza.
- Cada migración la escribe el dueño de las tablas y la revisa B.
- El nombre empieza con el módulo: `peticiones_agrega_vista_en`.

### 9.3 Usuarios de base de datos

| Usuario | Permisos |
|---|---|
| `sgda_app` | `SELECT`, `INSERT`, `UPDATE` en las tablas del negocio; solo `INSERT` y `SELECT` en la bitácora |
| `sgda_migraciones` | Cambios de esquema; solo lo usan las migraciones |
| `sgda_lectura` | Solo `SELECT`, para reportes y revisiones |

### 9.4 Filtros, índices y EXPLAIN

1. **Cada endpoint de lista declara su lista blanca de filtros** (un esquema Pydantic). Un filtro desconocido responde 400.
2. **El repositorio arma la consulta sumando condiciones** solo para los filtros presentes, siempre con SQLAlchemy.
3. **Rango de fechas obligatorio con tope** (por ejemplo, 93 días). Si no llega, el servidor usa uno por defecto.
4. **Índices compuestos según la forma de la consulta,** no uno por filtro: primero las columnas de igualdad, al final la de rango. Ejemplo para dietas programadas: `(servicio_id, fecha)` para "mi piso entre fechas" y `(fecha)` para "todas las áreas entre fechas".
5. **No indexar solas las columnas con pocos valores** (estado, franja).
6. **Búsqueda de texto `q`** solo en las columnas que define cada lista y siempre dentro del rango de fechas: número → coincidencia exacta (cama); texto → prefijo (`LIKE 'Cast%'`). FULLTEXT solo si EXPLAIN lo justifica.
7. **Paginación** con 50 filas por defecto y 200 como máximo. Orden estable (fecha y `id`).
8. **Comprobar con EXPLAIN.** Cada dueño corre `EXPLAIN` (y `EXPLAIN ANALYZE`) sobre las combinaciones de filtros más comunes de sus listas, con los datos semilla de un año. Si aparece `type = ALL`, un `rows` mucho mayor que las filas devueltas, o `Using filesort` / `Using temporary` en tablas grandes, ajusta el índice o la consulta. Los índices se crean en la migración del dueño y B los revisa.

| Columna de EXPLAIN | Bien | Mal |
|---|---|---|
| `type` | `ref`, `range`, `eq_ref` | `ALL` (lee toda la tabla) |
| `key` | El índice diseñado | `NULL` |
| `rows` | Cerca de las filas devueltas | Mucho mayor |
| `Extra` | Vacío o `Using index` | `Using filesort`, `Using temporary` en tablas grandes |

---

## 10. Archivos

- Los archivos viven en **MinIO**, dentro de la red del hospital. **Nunca** en MySQL como BLOB.
- La tabla ARCHIVO guarda los metadatos: nombre original, tipo real, tamaño, hash SHA-256, quién lo subió y cuándo. El objeto en MinIO se nombra por su hash y **nunca se modifica**.
- **MinIO no se expone al navegador.** Subidas y descargas pasan por el backend:
  - Subida: el backend valida tipo real (por contenido, no por extensión), tamaño y cantidad de filas antes de guardar.
  - Descarga: `GET /api/v1/archivos/{id}`; el backend revisa el permiso, entrega el archivo y registra la descarga en la bitácora. Respuesta con `Content-Disposition: attachment` y el tipo correcto.
  - Si algún día pesa en rendimiento, se agrega `X-Accel-Redirect` de Nginx. No se usan enlaces firmados.
- El archivo que un usuario subió se descarga después **exactamente igual**, con sus fórmulas.
- Respaldo diario de MySQL y de MinIO (RNF-10).

---

## 11. Seguridad

### 11.1 Sesión y CSRF

- Sesión de servidor en cookie: `sgda_sesion` con un valor aleatorio de 32 bytes, `HttpOnly; Secure; SameSite=Strict`. En la tabla de sesiones se guarda su **hash**, no el valor.
- Vence tras 10 minutos sin uso (valor configurable por Administración TI) y a las 12 horas como máximo. Se cambia el identificador al iniciar sesión. Salir o desactivar la cuenta la elimina de inmediato.
- CSRF: el servidor entrega la cookie `sgda_csrf` (legible por el frontend) ligada a la sesión; el frontend la envía en `X-CSRF-Token` en toda petición que no sea GET y el backend la compara con la de la sesión.
- No se usa JWT.

### 11.2 Contraseñas

```python
from argon2 import PasswordHasher
hasher = PasswordHasher(time_cost=2, memory_cost=19_456, parallelism=1)   # Argon2id, 19 MiB (mínimo OWASP)

def verificar(hash_guardado: str, clave: str) -> bool: ...
# Si hasher.check_needs_rehash(hash_guardado), se vuelve a calcular y guardar al ingresar.
```

- No se aceptan las últimas 5 contraseñas.
- Enlace de recuperación: aleatorio, guardado como hash, de un solo uso, vence en 30 minutos.
- No hay verificación en dos pasos en ningún rol (decisión del cliente, 28 nov 2026).

### 11.3 Autorización y validación

- Negar por defecto: cada caso de uso exige su permiso (`exigir_permiso(usuario, "peticiones.registrar")`).
- El permiso y el **alcance** se revisan en el servicio, no solo en la ruta: el contratista solo lo publicado, cada rol solo las novedades que le llegan, Docencia escribe convenios y hotelería solo los lee.
- Toda entrada se valida con esquemas Pydantic (tipos, rangos, longitudes).
- Solo SQLAlchemy o consultas con parámetros. **Nunca** SQL armado con texto.

- **Roles generales y líderes.** Cada rol, salvo Administración TI, tiene un rol líder (`nutricion_lider`, `enfermeria_lider`, `contratista_lider`, `docencia_lider`, `hoteleria_lider`) que tiene todos los permisos del rol más los reservados. Criterio del cliente: la información que viene de una fuente confiable (Dinámica, biométrico, Excel de convenios, formato de contingencia) o de la operación propia del rol la registra cualquier usuario del rol; la información que se agrega o modifica directamente en el sistema, sin fuente confiable, solo la registra el líder. Las peticiones extra quedan fuera del criterio (las hace cualquiera). El líder solo crea usuarios de su rol; no los edita, desactiva ni restablece. A un líder solo lo crea Administración TI.
- **El código nunca pregunta por el nombre del rol, sino por el permiso** (`exigir_permiso(usuario, "ajustes.registrar")`). Los permisos reservados se asignan solo a los roles líder en `rol_permiso`. Algunos permisos se otorgan por usuario al crearlo (`usuario_permiso`; en el MVP, `dietas.cancelar` para Nutrición): `exigir_permiso` revisa los del rol más los del usuario.

Clasificación de acciones:

| Rol | Cualquier usuario del rol (fuente confiable u operación propia) | Solo el líder del rol (información directa) |
|---|---|---|
| Nutrición clínica | Cargar listas de Dinámica y censo; corregir inconsistencias de una carga y aceptar sugerencias; descartar una carga antes de publicar; publicar y retirar versiones antes del corte; cancelar dietas (solo con el permiso otorgado al crear el usuario); peticiones extra; cerrar novedades de "muchas peticiones"; consultas | Corte y ventana de dietas de cada franja, antelación y umbral de peticiones (S-27); equivalencias de textos de las listas; criterios de prioridad, su orden y las secciones de cada uno; crear usuarios de Nutrición |
| Enfermería y Urgencias | Peticiones extra de todos los pacientes (registrar, modificar, cancelar); cerrar novedades de "muchas peticiones"; consultas | Crear usuarios de Enfermería y Urgencias |
| Contratista | Confirmar envíos; subir la contingencia de envíos (PC-02), también tardía; marcar no elaborada o no entregada con justificación; consultas | Crear usuarios del contratista |
| Docencia | Cargar el Excel de convenios (añadir, modificar o terminar convenios); consultas | Crear, editar o terminar un convenio por formulario; mantener el calendario de festivos; crear usuarios de Docencia |
| Hotelería | Cargar el reporte del biométrico y los formatos de contingencia de dietas y de comidas de médicos, también tardíos (se registra quién los sube); digitar y editar comidas de médicos; consultas y exportaciones | Parámetros del contrato (contratos, catálogo, costos, impuestos, franjas y sus horarios, periodos, plazo de entrega); cerrar el periodo a mano con justificación; resolver novedades; ajustes (añadir, anular o modificar registros); aprobar el cierre; crear usuarios de hotelería |
| Administración TI | Todo lo de usuarios y roles; único que crea líderes; tiempo de inactividad de la sesión | — |

### 11.4 Excel

**Al exportar** (utilidad de `core.exportacion`):

- XLSX: todo texto que venga de usuarios se escribe forzando el tipo texto, para que Excel nunca lo interprete como fórmula. `openpyxl` trata como fórmula cualquier texto que empiece con `=`, así que el tipo se fija a mano.
- CSV: se antepone `'` a los valores que empiecen con `=`, `+`, `-`, `@`, tabulación o retorno de carro.
- Las fórmulas que escribe el propio sistema (subtotales, totales) sí se permiten.

```python
PELIGROSOS = ("=", "+", "-", "@", "\t", "\r")

def escribir_texto(hoja, fila: int, columna: int, valor: str) -> None:
    celda = hoja.cell(row=fila, column=columna, value=valor)
    celda.data_type = "s"          # siempre texto, aunque empiece con "="

def valor_csv(valor: str) -> str:
    return "'" + valor if valor.startswith(PELIGROSOS) else valor
```

**Al leer** (lectores de carga): xlsx con `load_workbook(ruta, read_only=True, data_only=True)`; xls con `xlrd.open_workbook(ruta)` (xlrd no evalúa fórmulas: lee el valor guardado). Los identificadores (cama, ingreso, historia, documento) se leen siempre como texto: un número de Excel `41001.0` se convierte a `"41001"`. Los lectores descartan al leer las columnas que el SGDA no usa (en el censo: CAT, GRAD, FUERZA, DIAS, COD DIAG, DIAGNOSTICO) y ubican cada columna por el texto de su encabezado, no por su letra. Se usa el valor que Excel ya calculó; nunca se evalúan fórmulas. Si una celda con fórmula llega sin valor calculado, la fila queda con el error "Abre el archivo en Excel, guárdalo y vuelve a subirlo".

**Listas de Dinámica:** no son una tabla de columnas fijas sino bloques por paciente (Cama, Paciente, Área de servicio, Fecha y la tabla Dieta, Observaciones, Restricciones). El lector recorre filas buscando las etiquetas, no posiciones fijas, y compara textos siempre normalizados (mayúsculas, sin tildes, espacios simples). Las fechas vienen en texto en español («4 de mayo de 2026 15:43») y se convierten con una tabla de meses propia, sin depender del locale del servidor. Los textos libres (dieta, observaciones, restricciones) se reconocen con `equivalencia_texto`, nunca con reglas escritas en el código, para que Nutrición pueda enseñar textos nuevos sin un despliegue.

### 11.5 Datos personales y cifrado

| Capa | Qué se hace |
|---|---|
| En tránsito | TLS del navegador a Nginx y, dentro de la red, del backend a MySQL y a MinIO |
| En reposo | Cifrado de tablas de InnoDB, cifrado del lado del servidor en MinIO y respaldos cifrados (AES-256 de RNF-01) |
| Por columna | Ninguna columna en el MVP; si aparece un secreto que haya que descifrar, se cifra con AES-256-GCM |
| Hash | Contraseñas (Argon2id), sesiones y enlaces de recuperación (SHA-256) |

Además:

- Nombres, documentos y dietas no se cifran por columna (se buscan y filtran); se protegen con lo anterior, permisos por rol y minimización.
- Nunca datos personales en URL, registros de errores, eventos ni mensajes de trabajos.
- Nunca datos reales fuera de producción: desarrollo y pruebas usan solo los datos semilla.
- No se guardan plantillas biométricas, solo identificador y hora (RNF-09).

### 11.6 Registros (logs)

- Registros en formato JSON con un identificador por petición, nivel y módulo.
- Sin datos personales ni de salud: identificadores internos sí, nombres y documentos no.
- La bitácora (`auditoria`) es otra cosa: es el registro legal de quién hizo qué, sobre qué y cuándo, con valores antes y después.

### 11.7 Secretos

- En el servidor: **secretos de Docker Compose** (archivos montados en `/run/secrets/`), cada servicio con los suyos. Nunca en variables de entorno, en la imagen ni en el repositorio.
- `.env` solo para configuración no secreta.
- Secretos de desarrollo: se comparten en el **gestor de contraseñas del equipo** (por ejemplo, Bitwarden), nunca por chat.
- Secretos de producción: los genera y custodia TI del hospital.
- `gitleaks` en el pre-commit y en la integración continua.
- Secretos del sistema: contraseñas de MySQL (aplicación, migraciones, lectura), claves de MinIO, clave de sesión y CSRF, credenciales del correo saliente y llavero de cifrado de InnoDB.

### 11.8 Dependencias

- Versiones fijas con archivo de bloqueo: `requirements` con versiones exactas y hashes (o `uv.lock`) y `package-lock.json`.
- `pip-audit` y `npm audit` en cada pull request y cada semana. Una vulnerabilidad alta o crítica falla la integración continua.
- Actualizaciones por pull request de Dependabot o Renovate, aceptadas solo si pasan las pruebas.
- Antes de agregar una librería se justifica en el pull request.

---

## 12. Formato de la API y errores

- Rutas, métodos y códigos según el mapa de API: GET consulta, POST crea o ejecuta una acción, PATCH modifica parte de un registro. No se usan PUT ni DELETE.
- JSON con nombres de campo en `snake_case` y en español, iguales a los del modelo.
- Fechas `AAAA-MM-DD`; instantes ISO 8601 con zona (`2026-11-08T17:41:00Z`).
- Listas paginadas:

```json
{ "elementos": [ … ], "total": 128, "pagina": 1, "tamano": 50 }
```

- Errores, siempre con el mismo formato y mensajes del glosario que el usuario entienda:

```json
{
  "error": {
    "codigo": "periodo_aprobado",
    "mensaje": "El periodo Noviembre 2026 ya fue aprobado por M. Ortega el 2 dic a las 15:10. Ya no se puede modificar.",
    "campos": {}
  }
}
```

| Código HTTP | Cuándo | `campos` |
|---|---|---|
| 400 | Datos que no pasan la validación | Error por campo, por ejemplo `{"cantidad": "Máximo 2 por petición"}` |
| 401 | Sin sesión o sesión vencida | — |
| 403 | El rol no puede hacer la operación o el registro está fuera de su alcance | — |
| 404 | El registro no existe | — |
| 409 | Choca con el estado actual (periodo aprobado, versión retirada, otra persona ya lo cambió, tarea en curso) | — |

Las excepciones de dominio (`Conflicto`, `NoEncontrado`, `SinPermiso`, `DatosInvalidos`) se definen en `core.errores`, y un solo manejador las traduce a este formato.

---

## 13. Calidad, pruebas y forma de trabajo

### 13.1 Estilo de código

- Python: `ruff` para lint y formato. JavaScript: `eslint` y `prettier`. Se corren en el pre-commit y en la integración continua.
- Nombres del dominio en español, iguales al modelo y al glosario (`peticion`, `franja`, `liquidacion`); palabras técnicas pueden ir en inglés si son de la librería (`router`, `query`).

### 13.2 Pruebas

| Qué | Cómo | Dónde |
|---|---|---|
| Reglas de dominio y lectores | Pruebas unitarias con `pytest`, los lectores con los archivos de muestra | `backend/pruebas/<modulo>/` |
| Endpoints | Pruebas de integración con el cliente de pruebas de FastAPI contra **MySQL en Docker** (no SQLite: hay que probar bloqueos y restricciones) | `backend/pruebas/<modulo>/` |
| Concurrencia | Al menos una prueba por acción con bloqueo: dos peticiones a la vez, una gana y la otra recibe 409 o la misma respuesta idempotente | `backend/pruebas/concurrencia/` |
| Componentes y páginas | Vitest y Testing Library | `frontend/src/**/__tests__/` |
| Punta a punta | Un periodo completo (fase 4 del plan) | `pruebas-e2e/` |

- Cobertura de 70 % o más en `cierre` y `liquidacion` (RNF-12).
- Prueba de carga antes de la entrega: 100 usuarios simultáneos, 0 % de fallos y p95 ≤ 2 s (RNF-02).

### 13.3 Ramas, commits y pull requests

- `main` protegida: solo entra por pull request con la integración continua en verde y una revisión.
- Ramas cortas con el paquete como prefijo: `p4/cancelar-peticion`, `b2/revisar-carga`.
- Commits con el formato `tipo(modulo): descripción`, en español: `feat(peticiones): cancelar una petición`, `fix(envios): 409 al confirmar dos veces`. Tipos: `feat`, `fix`, `refactor`, `test`, `docs`, `chore`.
- Pull requests pequeños (idealmente menos de 400 líneas) y con la lista de revisión de la sección 15.

### 13.4 Integración continua

Cada pull request corre: lint y formato, pruebas, `import-linter`, una sola cabeza de Alembic, `pip-audit`, `npm audit`, `gitleaks` y el build del frontend.

### 13.5 Decisiones de arquitectura (ADR)

Toda decisión que cambie esta guía o que se tome entre varias opciones queda en `docs/adr/NNN-titulo.md`: contexto, decisión, opciones descartadas y consecuencias. Las decisiones tomadas hasta hoy (stack, sesión, MinIO, tabla de trabajos, consulta periódica para avisos, niveles de módulos) son los primeros ADR.

### 13.6 Entorno y datos semilla

- `docker compose up` levanta Nginx, backend, trabajador, MySQL y MinIO. Nadie instala MySQL a mano.
- Los datos semilla son los del prototipo (mismos pacientes, camas, médicos, usuarios y periodo 1–15 nov) más un año de volumen realista para probar índices. Cada paquete mantiene las semillas de sus tablas.
- Las semillas del contrato 2026-2030 (horarios de las franjas, ventanas de dietas, corte de 30 minutos, catálogo con códigos, impuestos, presupuesto por vigencia, festivos de Colombia y equivalencias de textos iniciales) las mantiene P2 (parámetros) y P3 (equivalencias); los valores salen del modelo de datos, secciones 2.2, 2.3.1 y 2.10.
- Los lectores se prueban con los archivos reales anonimizados que entregó el cliente (censo .xls, listado y novedades de convenios .xlsx) y con una lista de Dinámica de ejemplo armada con los casos de las fotos (combinaciones, dos registros, Nada vía oral, observaciones por tiempo de comida). Van en `backend/pruebas/<modulo>/archivos/`. Nunca datos reales sin anonimizar.
- Prueba de aceptación de la liquidación (RNF-08): las cantidades y precios de la factura de octubre 2026 deben dar los mismos totales (P10).

### 13.7 Supuestos en el código

Los supuestos que el cliente aún no confirma están en `docs/supuestos-por-confirmar.md` (S-01 a S-37; lo que no entra al MVP, SH-01 a SH-05). Mientras no se confirmen:

1. **Se implementan tal como dice el supuesto**, nunca con una variante propia.
2. **Deben ser fáciles de cambiar:** un valor de `parametro_sistema` o de una tabla de configuración (corte, ventanas, antelaciones, umbrales, impuestos, horarios), una regla con nombre en `dominio.py` (por ejemplo, `dieta_que_se_cobra()` para S-31 o `estado_frente_al_convenio()` para S-01) o una función del lector (S-28 a S-36). Nada de constantes repetidas en varios lugares.
3. **Cada uno tiene su prueba con el número en el nombre:** `test_s31_combinacion_cobra_la_de_mayor_costo`, `test_s30_dos_registros_se_programan`. Si el cliente cambia el supuesto, la prueba muestra qué hay que tocar.
4. Quien descubra un supuesto nuevo lo agrega al archivo en el mismo pull request y lo menciona en la descripción.
5. Lo que está en «Fuera del MVP (Should)» no se construye, aunque sea fácil.

---

## 14. Módulo de muestra completo

Ejemplo de referencia para copiar la estructura. Es una **versión reducida** de peticiones extra: registrar un adicional con hora de entrega y listar con filtros. El módulo real lo hace P4 con todo su alcance (peticiones de dieta, modificar, cancelar, marcas y novedades). Las reglas salen del modelo de datos (sección 2.5) y del mapa de API (sección 8).

Lo que muestra el ejemplo:

- Reglas puras en `dominio.py`, probables sin base de datos (hora de entrega, `editable_hasta`, límites).
- Llamadas a servicios públicos de módulos inferiores (`parametros`, `programacion`) dentro de la misma transacción.
- Regla de unicidad con columna generada e índice único, traducida a 409.
- Evento para lo que puede esperar (`cierre` crea la novedad de "muchas peticiones").

### `modelos.py`

```python
from datetime import date, datetime
from sqlalchemy import Computed, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column
from sgda.core.db import Base

class PeticionExtra(Base):
    __tablename__ = "peticion_extra"

    id: Mapped[int] = mapped_column(primary_key=True)
    paciente_id: Mapped[int] = mapped_column(ForeignKey("paciente.id"))
    servicio_id: Mapped[int] = mapped_column(ForeignKey("servicio.id"))      # área que la pide
    seccion_id: Mapped[int] = mapped_column(ForeignKey("seccion.id"))
    cama_id: Mapped[int | None] = mapped_column(ForeignKey("cama.id"))
    menu_dieta_id: Mapped[int] = mapped_column(ForeignKey("menu_dieta.id"))  # adicional o dieta
    es_dieta: Mapped[bool] = mapped_column(default=False)
    cantidad: Mapped[int]
    fecha: Mapped[date]                                                      # fecha local de servicio
    entrega_tipo: Mapped[str] = mapped_column(String(10))                    # ahora | franja | hora
    hora_entrega: Mapped[datetime]                                           # UTC
    franja_id: Mapped[int] = mapped_column(ForeignKey("franja.id"))         # normal o intermedia
    editable_hasta: Mapped[datetime | None]                                  # vacío si es "Ahora"
    estado: Mapped[str] = mapped_column(String(20), default="registrada")
    prioridad_orden: Mapped[int | None]                                      # copia al registrar
    criterio_prioridad_id: Mapped[int | None] = mapped_column(ForeignKey("criterio_prioridad.id"))
    registrada_por: Mapped[int] = mapped_column(ForeignKey("usuario.id"))
    registrada_en: Mapped[datetime]
    # Única por paciente, producto, fecha y franja mientras no esté cancelada (NULL no choca en un UNIQUE)
    clave_unica: Mapped[str | None] = mapped_column(String(80), Computed(
        "IF(estado = 'cancelada', NULL, CONCAT_WS('·', paciente_id, menu_dieta_id, fecha, franja_id))",
        persisted=True), unique=True)
    version: Mapped[int] = mapped_column(default=1)

    __mapper_args__ = {"version_id_col": version}
    __table_args__ = (
        Index("ix_peticion_servicio_fecha", "servicio_id", "fecha"),            # filtro por piso entre fechas
        Index("ix_peticion_fecha_franja_estado", "fecha", "franja_id", "estado"),  # Por despachar y hotelería
        Index("ix_peticion_paciente_fecha_franja", "paciente_id", "fecha", "franja_id"),  # umbral de "muchas peticiones"
    )
```

### `esquemas.py`

```python
from datetime import date, datetime, timedelta
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

class PeticionNueva(BaseModel):
    model_config = ConfigDict(extra="forbid")
    paciente_id: int
    menu_dieta_id: int
    cantidad: int = Field(ge=1)                    # el máximo depende del producto: lo revisa el dominio
    entrega_tipo: Literal["ahora", "franja", "hora"]
    franja_id: int | None = None                   # si entrega_tipo = franja
    hora_entrega: datetime | None = None           # si entrega_tipo = hora

    @model_validator(mode="after")
    def datos_de_entrega(self):
        if self.entrega_tipo == "franja" and self.franja_id is None:
            raise ValueError("Elige la franja de entrega")
        if self.entrega_tipo == "hora" and self.hora_entrega is None:
            raise ValueError("Elige la hora de entrega")
        return self

class Referencia(BaseModel):
    id: int
    nombre: str

class PeticionSalida(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    estado: str
    paciente_id: int
    servicio_id: int
    seccion_id: int
    menu_dieta_id: int
    es_dieta: bool
    cantidad: int
    fecha: date
    entrega_tipo: str
    hora_entrega: datetime
    franja_id: int
    editable_hasta: datetime | None
    prioridad_orden: int | None
    registrada_en: datetime
    novedad_creada: bool = False
    version: int

class FiltrosPeticiones(BaseModel):
    model_config = ConfigDict(extra="forbid")          # filtro desconocido → 400
    desde: date
    hasta: date
    franja_id: int | None = None
    servicio_id: int | None = None
    estado: Literal["registrada", "enviada", "cancelada", "no_elaborada", "no_entregada"] | None = None
    q: str | None = Field(default=None, max_length=60)
    pagina: int = Field(default=1, ge=1)
    tamano: int = Field(default=50, ge=1, le=200)

    @model_validator(mode="after")
    def rango_acotado(self):
        if self.hasta < self.desde or self.hasta - self.desde > timedelta(days=93):
            raise ValueError("El rango de fechas debe ser de máximo 93 días")
        return self

class PaginaPeticiones(BaseModel):
    elementos: list[PeticionSalida]
    total: int
    pagina: int
    tamano: int
```

### `dominio.py`

Reglas puras: reciben datos ya leídos y devuelven un resultado o lanzan un error de dominio. No importan SQLAlchemy ni FastAPI.

```python
from dataclasses import dataclass
from datetime import datetime, timedelta
from sgda.core.errores import Conflicto, DatosInvalidos

@dataclass(frozen=True)
class FranjaDelDia:                 # lo que entrega parametros.franjas_del_dia()
    id: int
    nombre: str
    tipo: str                       # normal | intermedia
    inicio: datetime                # UTC
    fin: datetime                   # UTC

@dataclass(frozen=True)
class Producto:                     # lo que entrega parametros.obtener_item()
    id: int
    nombre: str
    categoria: str                  # dieta | adicional | menu_medico
    cantidad_maxima: int | None
    franjas_normales: frozenset[int]

def hora_de_entrega(tipo: str, ahora: datetime, franja: FranjaDelDia | None,
                    hora_pedida: datetime | None) -> datetime:
    if tipo == "ahora":
        return ahora
    if tipo == "franja":
        return franja.inicio
    if hora_pedida < ahora:
        raise DatosInvalidos({"hora_entrega": "La hora de entrega ya pasó"})
    return hora_pedida

def franja_que_contiene(franjas: list[FranjaDelDia], instante: datetime) -> FranjaDelDia:
    return next(f for f in franjas if f.inicio <= instante < f.fin)   # normales + intermedias cubren el día

def validar_adicional(producto: Producto, franja: FranjaDelDia, cantidad: int) -> None:
    if producto.categoria != "adicional":
        raise DatosInvalidos({"menu_dieta_id": "Este ejemplo solo registra adicionales"})
    if franja.tipo == "normal" and franja.id not in producto.franjas_normales:
        raise DatosInvalidos({"menu_dieta_id": f"{producto.nombre} no se ofrece en {franja.nombre.lower()}"})
    # En una franja intermedia se puede pedir cualquier adicional vigente.
    if producto.cantidad_maxima and cantidad > producto.cantidad_maxima:
        raise DatosInvalidos({"cantidad": f"Máximo {producto.cantidad_maxima} por petición"})

def editable_hasta(tipo: str, entrega: datetime, antelacion_min: int) -> datetime | None:
    return None if tipo == "ahora" else entrega - timedelta(minutes=antelacion_min)

def supera_umbral(productos_distintos: int, umbral: int) -> bool:
    return productos_distintos == umbral          # solo al llegar: la novedad se crea una vez
```

### `repositorio.py`

```python
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from sgda.core.errores import Conflicto
from .modelos import PeticionExtra
from .esquemas import FiltrosPeticiones

def agregar(db: Session, peticion: PeticionExtra) -> PeticionExtra:
    try:
        with db.begin_nested():                  # punto de guardado: el UNIQUE no tumba la transacción
            db.add(peticion)
            db.flush()
    except IntegrityError as e:
        if "clave_unica" in str(e.orig):
            raise Conflicto("Ya hay una petición de ese producto para el paciente en esa franja.",
                            codigo="ya_existe")
        raise
    return peticion

def productos_distintos(db: Session, paciente_id: int, fecha, franja_id: int) -> int:
    return db.scalar(
        select(func.count(func.distinct(PeticionExtra.menu_dieta_id)))
        .where(PeticionExtra.paciente_id == paciente_id, PeticionExtra.fecha == fecha,
               PeticionExtra.franja_id == franja_id, PeticionExtra.estado != "cancelada"))

def listar(db: Session, f: FiltrosPeticiones, servicio_id: int | None, pacientes: list[int] | None):
    consulta = select(PeticionExtra).where(PeticionExtra.fecha.between(f.desde, f.hasta))
    if servicio_id is not None:
        consulta = consulta.where(PeticionExtra.servicio_id == servicio_id)
    if f.franja_id is not None:
        consulta = consulta.where(PeticionExtra.franja_id == f.franja_id)
    if f.estado is not None:
        consulta = consulta.where(PeticionExtra.estado == f.estado)
    if pacientes is not None:
        consulta = consulta.where(PeticionExtra.paciente_id.in_(pacientes))

    total = db.scalar(select(func.count()).select_from(consulta.subquery()))
    elementos = db.scalars(
        consulta.order_by(PeticionExtra.fecha.desc(), PeticionExtra.id.desc())
        .limit(f.tamano).offset((f.pagina - 1) * f.tamano)
    ).all()
    return elementos, total
```

### `servicio.py`

```python
from sgda.core.db import caso_de_uso
from sgda.core import eventos
from sgda.core.configuracion import valor as parametro
from sgda.core.seguridad import exigir_permiso
from sgda.core.tiempo import ahora_utc, fecha_local
from sgda.modulos.auditoria import servicio as auditoria
from sgda.modulos.parametros import servicio as parametros
from sgda.modulos.programacion import servicio as programacion
from . import repositorio, dominio
from .esquemas import PeticionSalida
from .modelos import PeticionExtra

@caso_de_uso
def registrar(db, usuario, datos) -> dict:
    exigir_permiso(usuario, "peticiones.registrar")
    ahora = ahora_utc()

    # 1. Dónde está el paciente hoy (servicio público de programacion): piso, sección y cama del último censo.
    #    Enfermería y Nutrición piden para cualquier paciente (no están atadas a un piso).
    ubicacion = programacion.ubicacion_actual(db, datos.paciente_id)

    # 2. Hora de entrega y franja (normal o intermedia) con los horarios vigentes.
    fecha = fecha_local(datos.hora_entrega or ahora)
    franjas = parametros.franjas_del_dia(db, fecha)
    elegida = next((f for f in franjas if f.id == datos.franja_id), None)
    entrega = dominio.hora_de_entrega(datos.entrega_tipo, ahora, elegida, datos.hora_entrega)
    franja = dominio.franja_que_contiene(franjas, entrega)

    # 3. Periodo de la fecha: FOR SHARE; 409 si está cerrando, en revisión o aprobado.
    parametros.exigir_periodo_abierto(db, fecha)

    # 4. Producto y límites.
    producto = parametros.obtener_item(db, datos.menu_dieta_id, vigente_en=fecha)
    dominio.validar_adicional(producto, franja, datos.cantidad)

    prioridad = programacion.prioridad_de(db, datos.paciente_id, ubicacion.seccion_id)
    peticion = repositorio.agregar(db, PeticionExtra(
        paciente_id=datos.paciente_id, servicio_id=ubicacion.servicio_id,
        seccion_id=ubicacion.seccion_id, cama_id=ubicacion.cama_id,
        menu_dieta_id=producto.id, es_dieta=False, cantidad=datos.cantidad, fecha=fecha,
        entrega_tipo=datos.entrega_tipo, hora_entrega=entrega, franja_id=franja.id,
        editable_hasta=dominio.editable_hasta(datos.entrega_tipo, entrega,
                                              parametro(db, "peticiones_antelacion_min")),
        prioridad_orden=prioridad.orden, criterio_prioridad_id=prioridad.criterio_id,
        registrada_por=usuario.id, registrada_en=ahora,
    ))                                                                 # 409 ya_existe si se repite

    # 5. Bitácora en la misma transacción; lo que puede esperar, por evento.
    auditoria.registrar(db, usuario, accion="crear", tabla="peticion_extra",
                        registro_id=peticion.id, despues={"cantidad": peticion.cantidad})
    eventos.publicar(db, "peticion_registrada", {"peticion_id": peticion.id})
    distintos = repositorio.productos_distintos(db, peticion.paciente_id, fecha, franja.id)
    novedad = dominio.supera_umbral(distintos, parametro(db, "muchas_peticiones_umbral"))
    # cierre escucha peticion_registrada y crea la novedad; aquí solo se avisa en la respuesta.
    return {**PeticionSalida.model_validate(peticion).model_dump(), "novedad_creada": novedad}

@caso_de_uso
def listar(db, usuario, filtros):
    exigir_permiso(usuario, "peticiones.consultar")
    pacientes = programacion.pacientes_que_coinciden(db, filtros.q) if filtros.q else None
    elementos, total = repositorio.listar(db, filtros, filtros.servicio_id, pacientes)
    return {"elementos": elementos, "total": total, "pagina": filtros.pagina, "tamano": filtros.tamano}

# Función pública para otros módulos (envios): no abre transacción, corre dentro de la del que llama.
def marcar_enviadas(db, peticion_ids: list[int], envio_id: int) -> None:
    ...
```

> En el módulo real, `registrar` también recibe peticiones de dieta (ventana de la franja, reemplazo de la dieta, `requiere_confirmacion`), que van en funciones propias de `dominio.py`.

### `api.py`

```python
from typing import Annotated
from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session
from sgda.core.db import sesion_bd
from sgda.core.idempotencia import con_idempotencia
from sgda.core.seguridad import usuario_actual
from . import servicio
from .esquemas import FiltrosPeticiones, PaginaPeticiones, PeticionNueva, PeticionSalida

router = APIRouter(prefix="/peticiones-extra", tags=["peticiones"])

@router.post("", status_code=201, response_model=PeticionSalida)
@con_idempotencia                                    # misma Idempotency-Key → misma respuesta
def registrar(datos: PeticionNueva,
              idempotency_key: Annotated[str, Header()],
              db: Session = Depends(sesion_bd),
              usuario=Depends(usuario_actual)):
    return servicio.registrar(db, usuario, datos)

@router.get("", response_model=PaginaPeticiones)
def listar(filtros: Annotated[FiltrosPeticiones, Query()],
           db: Session = Depends(sesion_bd),
           usuario=Depends(usuario_actual)):
    return servicio.listar(db, usuario, filtros)
```

### Migración (extracto)

```python
# backend/migraciones/versions/xxxx_peticiones_crea_tabla.py
def upgrade():
    op.create_table("peticion_extra", ...)          # incluida la columna generada clave_unica STORED
    op.create_index("ux_peticion_clave_unica", "peticion_extra", ["clave_unica"], unique=True)
    op.create_index("ix_peticion_servicio_fecha", "peticion_extra", ["servicio_id", "fecha"])
    op.create_index("ix_peticion_fecha_franja_estado", "peticion_extra", ["fecha", "franja_id", "estado"])
    op.create_index("ix_peticion_paciente_fecha_franja", "peticion_extra", ["paciente_id", "fecha", "franja_id"])
```

### Pruebas (extracto)

```python
# Dominio: sin base de datos
def test_en_franja_intermedia_cualquier_adicional(gelatina_solo_en_onces, franja_intermedia):
    validar_adicional(gelatina_solo_en_onces, franja_intermedia, cantidad=1)   # no lanza

def test_supera_cantidad_maxima(yogur_max_2, almuerzo):
    with pytest.raises(DatosInvalidos) as e:
        validar_adicional(yogur_max_2, almuerzo, cantidad=3)
    assert e.value.campos == {"cantidad": "Máximo 2 por petición"}

def test_ahora_no_es_editable():
    assert editable_hasta("ahora", AHORA, 30) is None

# Endpoints: contra MySQL en Docker
def test_filtro_por_piso(cliente, sesion_enfermeria, semillas):
    r = cliente.get("/api/v1/peticiones-extra",
                    params={"desde": "2026-11-01", "hasta": "2026-11-08", "servicio_id": semillas.piso12.id})
    assert r.status_code == 200
    assert {p["servicio_id"] for p in r.json()["elementos"]} == {semillas.piso12.id}

def test_misma_peticion_dos_veces_responde_409(cliente, sesion_enfermeria, cuerpo_gelatina):
    cliente.post("/api/v1/peticiones-extra", json=cuerpo_gelatina, headers={"Idempotency-Key": "a"})
    r = cliente.post("/api/v1/peticiones-extra", json=cuerpo_gelatina, headers={"Idempotency-Key": "b"})
    assert r.status_code == 409 and r.json()["error"]["codigo"] == "ya_existe"

def test_periodo_en_revision_responde_409(cliente, sesion_enfermeria, periodo_en_revision, cuerpo_gelatina):
    r = cliente.post("/api/v1/peticiones-extra", json=cuerpo_gelatina, headers={"Idempotency-Key": "c"})
    assert r.json()["error"]["codigo"] == "periodo_en_revision"
```

---

## 15. Listas de revisión

### Antes de abrir un pull request

- [ ] El código respeta las capas y solo importa servicios públicos de módulos inferiores (`import-linter` en verde).
- [ ] Ninguna escritura en tablas de otro módulo.
- [ ] Todo caso de uso que escribe está marcado con `@caso_de_uso`, revisa permiso y alcance, y registra en la bitácora.
- [ ] Las acciones de cambio de estado bloquean, vuelven a validar y responden 409 con quién, qué y cuándo.
- [ ] Las acciones aceptan `Idempotency-Key`; las ediciones usan `version`.
- [ ] Nada pesado dentro de la petición; si tarda, es un trabajo con avance visible.
- [ ] Las listas tienen lista blanca de filtros, rango de fechas con tope, paginación e índices revisados con EXPLAIN.
- [ ] Sin datos personales en URL, registros, eventos ni trabajos.
- [ ] Textos de usuario exportados a Excel como texto.
- [ ] Pruebas de los casos nuevos, incluidos 400, 403 y 409.
- [ ] Migración con nombre del módulo y una sola cabeza.
- [ ] Sin secretos en el código ni en la configuración.
- [ ] La pantalla coincide con su ficha del prototipo (o la diferencia está anotada) en escritorio y móvil.

### Un paquete está listo cuando

- Sus pantallas de escritorio y móvil coinciden con Figma (o las diferencias están en su ficha).
- Sus endpoints responden como dice el mapa de API, incluidos 400, 403 y 409.
- Cada escritura queda en la bitácora.
- El flujo de su rol se puede hacer completo con los datos semilla.
- Sus consultas principales pasan la revisión con EXPLAIN.
