# Guía de implementación · F1 · Base frontend

Ubicación en el repositorio: `docs/guias/paquetes/f1-base-frontend.md`. Versión 1.0 · 29 nov 2026.
Paquete F1 del plan de construcción del MVP (4 puntos, días 1 a 3, persona A). Requisito: RNF-11.

Esta guía está escrita para que **un agente de IA haga la mayor parte de la implementación bajo la supervisión de una persona del equipo**. Dice qué construir, en qué orden, con qué restricciones y cómo saber que está terminado. No repite los documentos fuente: los cita para que el agente vaya a leer la regla completa cuando la necesite.

---

## 0. Cómo usar esta guía

### 0.1 Para el agente

1. Antes de escribir código, lee las secciones de la tabla 0.3 marcadas «Leer antes de empezar».
2. Trabaja **una tarea a la vez** (sección 4), en orden. Cada tarea termina en un pull request pequeño (idealmente menos de 400 líneas, sin contar fuentes, íconos y fichas) con sus pruebas.
3. **Figma es la fuente de verdad del diseño** [LT 4.5]. Para cada componente o pantalla, mira el nodo en Figma (con la herramienta de Figma si la tienes, o la captura de la ficha) antes de escribirlo. No copies píxeles: respeta estructura, textos, estados y flujo; el aspecto lo dan los tokens y los componentes. **No exportes código desde Figma** [LT 4.5], [DT «Frontend»].
4. Los textos de la interfaz son los del prototipo y su glosario [LT 4.2], [CF «Glosario»]. No escribas textos nuevos sin revisar el glosario.
5. Cuando dos documentos se contradigan, aplica la sección 7. Si encuentras una contradicción nueva, anótala en el pull request.
6. Al terminar cada tarea, entrega en la descripción del pull request: qué hiciste, cómo probarlo, capturas de escritorio (1440 px) y móvil (390 px), qué quedó pendiente y qué decidiste (con la fuente).

### 0.2 Para quien supervisa

- Revisa cada pull request con la lista de [LT 15] y los criterios de la tarea, y compara las capturas con Figma.
- Responde la sección 3 antes de que el agente llegue a la tarea que la necesita.
- F1 es dueño de `src/components/ui/`, `src/components/layout/` y las rutas: lo que otro paquete necesite ahí lo pide por pull request y tú lo revisas el mismo día [PLAN «Reglas», regla 1], [LT 4.1].

### 0.3 Documentos fuente

Abreviaturas: **[LT n]** lineamientos técnicos; **[API n]** mapa de API; **[MD n]** modelo de datos; **[DT]** decisiones técnicas; **[SUP S-nn]** supuestos; **[PLAN]** plan; **[CF]** convenciones de Figma; **[CM]** convenciones móviles; **[FC]** cambios de Figma del 29 nov.

| Abrev. | Documento | En el repositorio | En el proyecto de Claude | Leer antes de empezar |
|---|---|---|---|---|
| LT | Lineamientos técnicos | `docs/guias/lineamientos-tecnicos.md` | `claude/lineamientos-tecnicos.md` | 1, 2, 3, 4, 5.4, 6 (casos de avisos), 11.4–11.6, 12, 13, 15 |
| API | Mapa de API v2.6.1 | `docs/api/mapa-api.md` | `claude/mapa-api.md` | 1 completa, 3, 4, 16 |
| CF | Convenciones de Figma | `docs/prototipo/convenciones-figma.md` | `claude/convenciones-figma.md` | «Sistema de diseño v3», «Estructura de cada pantalla», «Glosario», «Otras reglas» (heurísticas 1 a 10) |
| CM | Convenciones móviles | `docs/prototipo/convenciones-movil.md` | `claude/convenciones-movil.md` | Todo |
| FC | Cambios de Figma del 29 nov | `docs/prototipo/figma-cambios-29nov.md` | `claude/figma-cambios-29nov.md` | Todo (manda sobre CF donde difieren) |
| DT | Decisiones técnicas | `docs/decisiones-tecnicas.md` | `claude/decisiones-tecnicas.md` | «Frontend y servidor web», «Seguridad», «Avisos», «Roles y líderes» |
| MD | Modelo de datos v1.6.1 | `docs/modelo/modelo-datos.md` | `claude/modelo-datos.md` | 2.1, 4 (`rol`), 16 |
| SUP | Supuestos | `docs/supuestos-por-confirmar.md` | `claude/supuestos-por-confirmar.md` | S-20, S-27 |
| PLAN | Plan de construcción | — | https://claude.ai/artifact/1gpUa2yHV8nYrEH8i7fBff | Filas F1; «Pantallas, endpoints y tablas»; «Trabajo repetido entre roles»; «Reglas» |
| Figma | Archivo Sisinfo project | — | https://www.figma.com/design/bOAz7k8hh6OarFr0jTgcZw/Sisinfo-project | Página «02 · Sistema de diseño v3»; página 01 por rol y sección «08 · Móvil» |

Orden de autoridad: respuestas del cliente y supuestos → modelo y mapa de API → Figma con [FC] → [CF] y [CM] → lineamientos → plan. Entre dos versiones del mismo tema, manda la más reciente.

---

## 1. Qué entrega F1 y qué no

### 1.1 Entrega [PLAN, fila F1; PLAN «Pantallas, endpoints y tablas», fila F1]

| Pieza | Detalle | Fuente |
|---|---|---|
| Proyecto React | Vite, JavaScript, ESLint, Prettier, Vitest, Testing Library | [LT 2], [LT 4.1] |
| Tokens | Variables CSS de las colecciones de Figma (color en modo Claro y Oscuro, dimensiones) y los 19 estilos de texto | [LT 4.2], [CF «Sistema de diseño v3»] |
| Los 20 componentes | Los del sistema de diseño de la página 02, con sus variantes y estado Foco | [CF «Sistema de diseño v3»], [CM «Componentes móviles»] |
| Estructura de pantalla | Cabecera (Pase con Línea del día), menú de secciones, barra de pestañas y hoja «Más», migas y «← Volver», desplegables de Historiales y Médicos, Ayuda, notificaciones de resultado, diálogos, hojas, «Salir sin guardar» | [CF «Estructura de cada pantalla»], [CF reglas 19–20], [CM «Navegación»] |
| Datos del servidor | `src/api/cliente.js`, configuración de TanStack Query, ayudas para trabajos (202), idempotencia y errores | [LT 4.3], [API 1] |
| Sesión en el navegador | `/auth/me`, acciones que solo ve el líder o quien tiene el permiso | [API 3], [PLAN fila F1] |
| Rutas por rol | Prefijos por rol, protección por rol y permiso, páginas de sin permiso y no encontrado | [LT 4.1], [CF heurística 9] |
| Avisos e inicio | Módulo **backend** `inicio` (`/panel`, `/notificaciones`) y en el frontend la campana con consulta periódica y el armado del panel | [API 4], [LT 5.1], [DT «Avisos»] |
| Estados comunes | Cargando, vacío, error, sin permiso y periodo aprobado | [LT 4.2] |
| Kit del prototipo | `docs/prototipo/<paquete>/` con una ficha por pantalla | [LT 4.5] |

### 1.2 No entrega (es de otro paquete)

| Qué | De quién |
|---|---|
| El contenido de cada pantalla (listas, formularios, detalles) | El paquete dueño de la pantalla [PLAN «Pantallas, endpoints y tablas»] |
| Ingreso, recuperar contraseña, Mi cuenta y su lógica | P1 (F1 deja la ruta, la estructura y el manejo de 401) |
| Pantallas compartidas (consulta de dietas, peticiones, envíos, bandeja de novedades, revisar carga) | P3, P4, P5, P9, B2 [PLAN «Trabajo repetido entre roles»] |
| Botón y servicio de exportación | P11 [PLAN «Reglas», regla 1] |
| Los proveedores de resumen y de avisos de cada rol | Cada paquete registra los suyos en `inicio` [API 4] |
| Nginx, Docker Compose y CI | B1 (F1 aporta los scripts de `npm` y revisa las reglas de caché) |

### 1.3 Quién depende de F1 [PLAN «Qué necesita cada paquete»]

Todos los paquetes necesitan desde el día 3 los componentes y la cabecera. Por eso el orden de la sección 4 deja primero tokens, componentes, cliente de la API y estructura de pantalla (T1 a T8), y después avisos, kit y pulido.

---

## 2. Restricciones que no se negocian

**Interfaz**

1. **Solo componentes, tokens y estilos del sistema de diseño.** Nunca colores, tamaños ni espaciados sueltos [LT 4.2], [CF «Otras reglas»].
2. Solo F1 crea componentes base en `src/components/ui/` y `src/components/layout/`; los paquetes trabajan en `src/features/<modulo>/` [LT 4.1].
3. Textos del prototipo y del glosario; fechas «8 nov», «8 nov · 12:41», «8 nov 2026» [CF «Glosario»].
4. Escritorio 1440 px y móvil 390 px (mínimo de RNF-11), con `@media` sobre los tokens, no con medidas fijas [LT 4.2], [CM «Tamaño»].
5. WCAG 2.2 AA: foco visible (variante Foco de cada componente), etiquetas en todos los campos, teclado completo, `Esc` cierra diálogos y hojas; ningún estado depende solo del color [LT 4.2], [CF «Otras reglas»].
6. Toda pantalla contempla cargando, vacío, error, sin permiso y periodo aprobado [LT 4.2].
7. Toda acción que cambia datos muestra su resultado con la Notificación; las irreversibles pasan antes por el Diálogo de confirmación, siempre el componente, nunca uno armado a mano [LT 4.2], [CF «Otras reglas»].
8. Una sola acción primaria habilitada por pantalla; lo destructivo en botón Alerta; diálogos con «Sí, + verbo» y «Cancelar» [CF heurística 4].
9. En móvil todo lo que se toca mide al menos 44 px; Pestaña y Fila de lista, 64 px [CM «Cómo se adapta el contenido»].

**Datos del servidor**

10. **Ningún componente usa `fetch` directamente:** todo pasa por `src/api/cliente.js` [LT 4.3].
11. Datos del servidor solo con TanStack Query; ningún componente guarda una copia en `useState` [LT 4.3].
12. Claves de consulta `[módulo, recurso, filtros]`; después de guardar se invalidan las claves afectadas [LT 4.3].
13. Consulta periódica solo donde se acordó: avisos cada 20 a 30 s y al volver a la pestaña; trabajos en curso cada 2 a 3 s [LT 4.3], [API 1.7], [API 4].
14. El frontend puede avisar antes, pero **el servidor decide** toda regla de negocio [LT 1 principio 3].
15. Las acciones que se muestran u ocultan dependen de los **permisos** de `/auth/me`, nunca del nombre del rol [API 3], [API 1.4].

**Seguridad en el navegador**

16. **Nunca `dangerouslySetInnerHTML`** [LT 4.4].
17. **Nunca la sesión ni datos de pacientes en `localStorage` o `sessionStorage`**; solo preferencias sin datos personales [LT 4.4].
18. **Nunca datos de pacientes en la URL**: rutas con identificadores internos [LT 4.4], [API 1.1].
19. CSP estricta: `script-src 'self'`, `style-src 'self'`, `font-src 'self'`, `connect-src 'self'`. Nada de scripts, estilos, fuentes ni íconos de CDN; nada de estilos en línea que la CSP bloquee [LT 3].
20. Sin datos personales en `console`, en errores reportados ni en textos de avisos [LT 11.5], [LT 11.6].

**Backend de `inicio`** (F1 lo escribe): mismas restricciones de la guía de B1, sección 2. Las más importantes aquí: `inicio` es de nivel 1 y **no importa ningún otro módulo**; los proveedores se registran [LT 5.3 regla 5], [LT 5.4].

**Forma de trabajo**

21. Commits `tipo(modulo): descripción` en español; ramas `f1/<tema>` [LT 13.3].
22. Antes de agregar una librería, se justifica en el pull request [LT 11.8]. Pocas dependencias [DT «Seguridad»].
23. Lo «Fuera del MVP (Should)» y las vistas Should o Could no se construyen [LT 13.7], [CF «Alcance actual»].

---

## 3. Decisiones que el agente no toma solo

| # | Pregunta | Propuesta por defecto | Antes de |
|---|---|---|---|
| E1 | Librería de rutas (no está en los documentos) | `react-router` (una dependencia, estándar) | T1 |
| E2 | Modo oscuro: Figma tiene modos Claro y Oscuro, pero ningún documento dice si el MVP lo ofrece | Se generan los tokens de los dos modos; el MVP muestra solo Claro y deja el modo listo detrás de `data-tema` | T3 |
| E3 | Simular la API mientras el backend no está (días 1 a 3) | MSW solo en desarrollo y pruebas, con respuestas copiadas de los ejemplos del mapa de API | T6 |
| E4 | Íconos | Exportar de Figma como SVG a `src/assets/iconos/` y usarlos como componentes; sin librería de íconos | T4 |
| E5 | Fechas y números | Solo `Intl.DateTimeFormat` y `Intl.NumberFormat` con `timeZone: 'America/Bogota'` y `es-CO`; sin librería de fechas | T6 |
| E6 | Formato de los bloques del panel (`/panel`): el mapa dice que siguen la Tarjeta indicador, pero no da el JSON | El de la tarea T11; se agrega a [API 4] en el mismo pull request | T11 |
| E7 | Qué hace el frontend tras un 401: el ejemplo de [LT 4.3] va a `/ingreso`; [CF heurística 9] pide «volver a la misma pantalla con los datos» | Ir a `/ingreso?volver=<ruta actual>` (la ruta solo lleva identificadores internos) y, al ingresar, regresar ahí. Lo escrito en un formulario se pierde salvo que el paquete lo guarde; se anota | T6 |
| E8 | Exportación de imágenes PNG en el kit del prototipo (`docs/prototipo/`) | **Acordado:** no versionar binarios PNG en Git; cada ficha enlaza directamente los nodos de escritorio y móvil en Figma (fuente vigente consultable vía MCP o navegador) | T13 |

---

## 4. Tareas en orden

### T0 · Preparación (sin código)

- Leer la tabla 0.3.
- Abrir en Figma la página «02 · Sistema de diseño v3» y recorrer los 20 componentes (tabla de T4).
- Llevar E1 a E5 a quien supervisa.
- Acordar con B1: scripts de `npm` para CI (`lint`, `test`, `build`), reglas de caché de Nginx y el ingreso mínimo para probar (decisión D1 de la guía de B1).

### T1 · Proyecto React

**Hacer**

- `frontend/` con Vite y React en JavaScript (JSDoc donde ayude) [LT 2]. Estructura de [LT 2 «Estructura del repositorio»]: `src/api/`, `src/tokens/`, `src/components/ui/`, `src/components/layout/`, `src/features/<modulo>/` (una carpeta por cada uno de los 14 módulos, con un `README.md` que dice su paquete), `src/rutas/`, `main.jsx`.
- Dependencias: React, `@tanstack/react-query`, la librería de rutas (E1). De desarrollo: Vite, ESLint, Prettier, Vitest, Testing Library, `jsdom`, MSW (E3). `package-lock.json` versionado [LT 11.8].
- ESLint con reglas que hagan cumplir la sección 2: prohibir `fetch` fuera de `src/api/` (`no-restricted-globals` o `no-restricted-syntax`), prohibir `dangerouslySetInnerHTML` (`react/no-danger`), prohibir `localStorage` y `sessionStorage` salvo en `src/preferencias.js`, prohibir importar de `src/features/<otro>` salvo por su `index.js` público.
- Scripts `dev`, `build`, `lint`, `format`, `test`.
- Vite: build con nombres con hash en `/assets/` (para la caché `immutable` de Nginx) [LT 3]; sin `eval` ni estilos inyectados en línea que la CSP bloquee (revisa que el CSS de producción vaya en archivos).
- Proxy de desarrollo de Vite hacia el backend en `/api`, para trabajar en el mismo origen [LT 1 principio 1].

**Aceptación**

- `npm run lint`, `npm test` y `npm run build` en verde; el build sirve en el Nginx de B1 sin errores de CSP en la consola.
- Un `fetch` en un componente o un `dangerouslySetInnerHTML` hacen fallar `npm run lint`.

### T2 · Fuentes propias

**Hacer**

- La CSP solo permite `font-src 'self'` [LT 3]: las fuentes se sirven desde el propio sistema, no desde Google Fonts.
- Fuentes del sistema de diseño (de los estilos de texto de Figma): **Big Shoulders Display** (Black y ExtraBold) y **Atkinson Hyperlegible Next** (Regular y Bold). Ambas tienen licencia OFL; guarda la licencia junto a los archivos `woff2` en `src/assets/fuentes/`.
- `@font-face` con `font-display: swap` y solo los pesos usados.

**Aceptación**

- En la red del navegador no hay peticiones a otros dominios; los textos se ven con las dos familias.

### T3 · Tokens

**Hacer**

- `src/tokens/` generado desde Figma, **no escrito a mano**: un script (`npm run tokens`) que toma las variables (por ejemplo, de la exportación de variables de Figma o de la herramienta de Figma) y produce `tokens.css`. Se versiona el resultado y el script.
- Colecciones del archivo [CF «Sistema de diseño v3»]:
  - «Color · Escudo HOMIL», modos Claro y Oscuro (28 variables): `fondo/base`, `fondo/superficie`, `fondo/deshabilitado`, `texto/tinta`, `texto/tinta-2`, `texto/sobre-azul`, `texto/sobre-oro`, `texto/deshabilitado`, `borde/linea`, `borde/control`, `borde/foco`, `accion/azul`, `accion/azul-suave`, `accion/azul-hover`, `estado/oro`, `estado/oro-suave`, `estado/oro-borde`, `estado/rojo`, `estado/rojo-suave`, `estado/exito`, `estado/exito-suave`, `marca/bronce`, `navegacion/fondo`, `navegacion/hover`, `navegacion/texto`, `navegacion/texto-activo`, `navegacion/indicador`, `navegacion/foco`.
  - «Dimensiones» (14 variables): `espacio/4`, `espacio/8`, `espacio/12`, `espacio/16`, `espacio/24`, `espacio/32`, `espacio/48`, `radio/4`, `radio/8`, `radio/12`, `radio/capsula`, `radio/hoja`, `borde/1`, `borde/2`.
- Nombres CSS: la ruta de Figma con `-` (`--fondo-base`, `--accion-azul-suave`, `--espacio-16`, `--radio-hoja`). Modo Claro en `:root`; Oscuro en `[data-tema="oscuro"]` (E2).
- Los 19 estilos de texto «SGDA v3» como clases utilitarias o variables compuestas (`--texto-cuerpo-*`), con familia, peso, tamaño y alto de línea de Figma: Display portada 96, Display XXL 56, Display M 48, Display L 40, Cifra 36, Marca 28, Cuerpo grande 26 y su fuerte, Título 22, Cuerpo 17 y Cuerpo fuerte, Secundario 15 y Secundario fuerte, Dato 15 y Dato fuerte, Etiqueta 13, Leyenda 12 y Leyenda fuerte, Dato pequeño 12.
- Puntos de corte: móvil hasta 767 px (diseño de 390), escritorio desde 1024 px (diseño de 1440); entre medio, el de escritorio fluido. Anotarlos en `tokens.css` como variables de referencia y en el README del frontend.

**Aceptación**

- Prueba (Vitest) que lee `tokens.css` y comprueba que están las 42 variables y los 19 estilos.
- ESLint o Stylelint (si se justifica) rechaza colores hexadecimales y medidas en `px` sueltas en `src/features/` y `src/components/`, salvo `1px` en bordes si el token no existe (anótalo).

### T4 · Los 20 componentes

**Hacer** en `src/components/ui/` (y `layout/` los de navegación), uno por carpeta con su `.jsx`, su `.module.css` y su prueba. Las propiedades salen de las variantes de Figma; mantén los nombres en español.

| Componente (Figma, nodo) | Propiedades y variantes en Figma | Notas para el desarrollo |
|---|---|---|
| Botón (51:43) | Texto; Tipo Primario/Secundario/Alerta; Tamaño Normal/Grande; Estado Normal/Hover/Foco/Deshabilitado | Hover y Foco con CSS (`:hover`, `:focus-visible`), no por propiedad; deshabilitado con `disabled` real; nota de «qué falta» al lado [CF «Estructura», regla 3] |
| Chip (51:58) | Texto; Tipo Prototipo/En línea/Contingencia/Plantilla/Filtro activo/Filtro/Cambio | El par Filtro/Filtro activo funciona como selector de una opción (`role="radio"` en un `radiogroup`); «Prototipo» no se usa en producción |
| Aviso (51:80) | Título; Detalle; Tipo Atención/Error/Info | `role="status"` (Info, Atención) o `role="alert"` (Error); ícono y texto, nunca solo color |
| Estado de la comida (51:30) | Estado Programada/Enviada/Consumida/Novedad/Cambió; Tamaño S/L | Siempre con texto al lado [CF] |
| Ícono (189:5506) | Tipo Advertencia/Error/Información/Éxito/Mensaje/Programada/Enviada/Cambio | SVG de Figma (E4); `aria-hidden` si hay texto al lado |
| Campo de texto (71:1443) | Etiqueta; Placeholder; Ayuda (y Mostrar ayuda); Mensaje de error; Fecha; Estado Normal/Foco/Error/Deshabilitado; Contenido Vacío/Con valor | `<label>` asociado; `aria-describedby` a ayuda y error; `aria-invalid`; con Fecha, selector de calendario, nunca fecha escrita a mano [CF heurística 5]; «(opcional)» en la etiqueta cuando aplica [CF heurística 4] |
| Acción en línea (71:1453) | Texto; Estado Normal/Hover/Foco/Deshabilitado | Enlace o botón según navegue o actúe; nombre accesible con el objeto («Ver detalle de la cama 405») [CF «Otras reglas»] |
| Tarjeta indicador (71:1471) | Título; Valor; Detalle; Tono Neutro/Atención/Error/Éxito | Admite una Acción en línea dentro del bloque y la regla lateral la cubre [CF regla 11]; el tono también se dice en el texto |
| Notificación (71:1472) | Mensaje; Acción; Mostrar acción | Ver T7: 2,5 s, 5 s con «Deshacer», error sin cierre automático; `role="status"` |
| Diálogo de confirmación (71:1475) | Título; Mensaje | `role="alertdialog"`, foco atrapado, `Esc` cierra, foco vuelve al botón que lo abrió; botones «Cancelar» y «Sí, + verbo»; 358 px en móvil [CM] |
| Opción de lista (82:2099) | Título; Descripción (y Mostrar descripción); Estado Normal/Hover/Foco | Para buscadores y listas desplegables (`role="option"`); muestra opciones al abrirse [CF heurística 6] |
| Zona de carga (85:2051) | Instrucción; Formatos; Archivo; Detalle; Mensaje; Mensaje de error; Estado Vacía/Con archivo/Error | Arrastrar y soltar y botón; solo muestra el archivo elegido; la subida y la validación son de B2 |
| Miga (466:6739) | Texto; Tipo Enlace/Actual/Volver; Estado Normal/Foco | `nav aria-label="Migas de pan"`; separador «›»; «Volver» con «← Volver a …» cuando se conoce el origen [CF regla 19, heurística 6] |
| Ítem de navegación (82:2087) | Texto; Inicio; Tipo Enlace/Desplegable; Estado Normal/Hover/Activo/Foco | Activo con `aria-current="page"`; Desplegable con `aria-expanded` |
| Menú de secciones (82:2167) | Rol (variantes por rol) | En código es un solo componente que recibe los ítems del rol (T8); las variantes «Contratista móvil» y «Comedor de médicos» no se usan [CF «Alcance actual»] |
| Pase (cabecera) (52:183) | Rol (texto de la sesión); Dispositivo Escritorio/Móvil; Horario Visible/Oculto/No aplica | Ver T5 |
| Línea del día (52:75) | Ancho Escritorio/Móvil | Franjas del día con la actual resaltada; datos de `GET /franjas?fecha=` (P2) [API 6] |
| Pestaña (623:8587) | Texto; Inicio; Estado Normal/Activo/Foco | Solo móvil; 64 px [CM] |
| Barra de pestañas (623:8638) | Rol (una variante por rol) | Solo móvil, fija abajo; un componente que recibe las pestañas del rol (T8) |
| Fila de lista (623:8688) | Título; Detalle; Valor; Mostrar detalle/valor/ícono/flecha; Ícono (cambio de instancia); Estado Normal/Resaltada/Seleccionada/Foco/Error | Reemplaza las tablas en móvil; toda la fila abre lo mismo que su acción [CM «Cómo se adapta el contenido»] |

Además, piezas de soporte que no son componentes de Figma pero hacen falta para cumplir sus reglas (también de F1, en `src/components/ui/`):

- **Tabla** de escritorio con encabezado y filas alineadas al mismo margen (`espacio/12`), filas resaltadas (oro suave, azul suave), filas desplegables de tres niveles con ▸/▾ accesibles, paginación completa «Anterior · Página 1 de N · Siguiente» y tamaño de página 25/50/100 [CF «Estructura», reglas 5 y 13; heurísticas 4 y 7]. En móvil la misma tabla se dibuja con Fila de lista.
- **Sección** sin caja (regla superior de 2 px en `texto/tinta`, 24 px arriba y abajo) y **pares clave–valor** [CF regla 14].
- **Riel de pasos** (hecho ✓, actual resaltado, siguientes en gris) [CF reglas 6 y 8].
- **Hoja inferior** (móvil) y **panel lateral** (escritorio) con «Cerrar» y `Esc` [CM], [CF].
- **Gráfica de barras horizontales** simple hecha con tokens (pista `accion/azul-suave`, barra `accion/azul`; problemas en `estado/oro`) [CF «Reportes»]. Solo si un paquete la pide antes del día 3; si no, la hace P11 con estos tokens.
- **Página de muestra** `/_componentes`, solo en desarrollo, con cada componente en todas sus variantes, para comparar con Figma.

**Aceptación**

- Cada componente con prueba de Testing Library que cubre sus variantes, su nombre accesible y el teclado (Tab llega, Enter/Espacio activa, `Esc` cierra donde aplica).
- Captura de `/_componentes` en 1440 y 390 px comparada con la página 02 de Figma, sin diferencias de estructura.
- Revisión de contraste: las combinaciones que usan los componentes son las documentadas como AA en Figma [CF «Sistema de diseño v3»].

### T5 · Cabecera, menú, pestañas y regreso

**Hacer** en `src/components/layout/`:

- **Pase (cabecera)**: escudo del HOMIL y marca (llevan al inicio del rol), sesión («Rol · nombre», cortada con puntos suspensivos en móvil), «Ayuda», «Mi cuenta» y «Salir» en escritorio; en móvil, Ayuda, Mi cuenta y Salir van en la hoja «Más» [CF «Sistema de diseño v3», Pase], [CM «Navegación»]. Propiedad Horario según la tarea: **Visible** (formularios que eligen o cumplen una franja), **Oculto** con «Ver horario del día» (inicios y vistas del día), **No aplica** (periodos, cierre, configuración, historiales) [CF Pase]. Cada pantalla declara su variante.
- **Menú de secciones** con los ítems exactos de Figma por rol, la sección actual en Activo y los desplegables:

| Rol | Menú de escritorio (Figma) | Desplegables | Barra de pestañas móvil | Hoja «Más» (móvil) |
|---|---|---|---|---|
| Nutrición clínica | Programación de hoy · Peticiones extra · Configuración · Historiales ▾ | Historiales: dietas, peticiones extra, versiones publicadas, cargas | Programación · Peticiones · Historiales · Más | Configuración; Ayuda, Mi cuenta, Salir |
| Enfermería y Urgencias | Dietas del piso · Peticiones extra · Historiales ▾ | Historiales: dietas, peticiones extra | Dietas · Peticiones · Historiales · Más | Ayuda, Mi cuenta, Salir |
| Contratista | Por despachar · Historial de envíos · Contingencia de envíos | — | Por despachar · Historial · Más | Contingencia de envíos; Ayuda, Mi cuenta, Salir |
| Hotelería | Periodo actual · Médicos ▾ · Archivos cargados · Periodos de liquidación · Reportes · Parámetros del contrato · Historiales ▾ | Médicos: Comidas de médicos, Médicos y convenios. Historiales: dietas, peticiones extra, envíos, cargas, ajustes, reportes | Periodo · Médicos · Archivos · Más | Periodos de liquidación, Reportes, Parámetros del contrato, Historiales; Ayuda, Mi cuenta, Salir |
| Docencia | Convenios del mes · Festivos · Historiales ▾ | Historiales: convenios, cargas del Excel | Convenios · Historiales · Más | Festivos; Ayuda, Mi cuenta, Salir |
| Administración TI | Inicio · Usuarios · Roles y permisos · Historiales ▾ | Historiales: usuarios y permisos | Inicio · Usuarios · Roles · Más | Historiales; Ayuda, Mi cuenta, Salir |

  Fuentes: componentes Menú de secciones y Barra de pestañas de la página 02; [CF «Orden actual de …»], [CM «Navegación»], [FC]. «Configuración» de Nutrición, «Festivos» de Docencia y algunos ítems de la hoja «Más» solo los ven quienes tienen el permiso (por ejemplo, el líder: [SUP S-27], [DT «Roles y líderes»]); si un usuario no tiene ninguna acción en esa sección, el ítem no aparece (regla 15 de la sección 2). Para cada historial, el endpoint está en [API 16].

- Los ítems del menú salen de **un solo archivo de configuración por rol** (`src/rutas/menus.js`) que también usan las rutas, para que menú y rutas no se separen.
- **Desplegables** Historiales ▾ y Médicos ▾: se cierran con `Esc`, al hacer clic fuera y al salir el puntero (0,3 s) [CF regla 19]. En móvil son hojas con «Cerrar» [CM].
- **Regreso** [CF regla 19]: componente `Migas` (jerarquía clara) y `Volver` («← Volver», que regresa al origen real con el historial del navegador y dice a dónde vuelve cuando lo sabe). Cada pantalla declara cuál usa.
- **Salir sin guardar**: ayuda para formularios largos que abre «¿Salir sin guardar?» con «Seguir editando» y «Sí, salir sin guardar» (Alerta) al cancelar o navegar con cambios [CF heurística 5].
- Estructura base `Pantalla` que arma cabecera, menú o pestañas, migas o volver, titular (título, subtítulo de contexto y estado, una acción primaria) y contenido [CF «Estructura de cada pantalla»].

**Aceptación**

- Para cada rol, captura del esqueleto en 1440 y 390 px igual al inicio de ese rol en Figma (sin el contenido, que es de cada paquete).
- La barra de pestañas queda fija al desplazar; la hoja «Más» se abre y se cierra con su botón y con `Esc`.
- Navegación completa con teclado por cabecera, menú y desplegables.

### T6 · Cliente de la API y TanStack Query

**Hacer** en `src/api/` [LT 4.3], [API 1]:

- `cliente.js` como el ejemplo de [LT 4.3]: prefijo `/api/v1`, `credentials: 'same-origin'`, `X-CSRF-Token` desde la cookie `sgda_csrf` en todo lo que no sea GET, `Idempotency-Key` cuando se pasa, `ErrorApi` con `estado`, `codigo` y `campos`, 204 y 304 → `null`.
- 401 → `/ingreso?volver=<ruta>` (E7). El cliente no conoce pantallas: emite el evento y la ruta decide.
- Subida `multipart/form-data` (para B2) y descarga de archivos (`Content-Disposition: attachment`) sin cambiar de página [API 1.1], [API 1.8].
- `consultas.js` con el `QueryClient` de [LT 4.3] (`staleTime` 30 s; sin reintento en 4xx; mutaciones sin reintento).
- Ayudas para los paquetes:
  - `useClaveIdempotencia()`: un UUID (`crypto.randomUUID()`) que se crea al abrir el formulario o el diálogo y se **reutiliza** si se reintenta [API 1.6], [LT 7.4 regla 7].
  - `useTrabajo(trabajoId)` o `useRecurso(ruta)`: consulta cada 2 a 3 s mientras el estado sea `pendiente` o `en_proceso` y devuelve el avance («Revisando 1.486 filas…») [API 1.7].
  - `useAccionConConfirmacion()`: si la respuesta es 409 `requiere_confirmacion`, muestra los efectos en el Diálogo de confirmación y repite con `confirmar: true` y la misma clave [API 1.6].
  - `erroresDeCampo(error)`: pasa `error.campos` a los Campo de texto, pone el foco en el primero y deja un resumen arriba [CF heurística 9].
  - Mensajes: 403 → página o aviso «No tienes permiso…»; 404 → página de no encontrado; 409 → el `mensaje` del servidor tal cual (ya dice quién, qué y cuándo) [API 1.9]; error de red → notificación «No se pudo guardar · tus datos siguen aquí» con «Reintentar» [CF heurística 9].
- Formato de fechas y dinero en `src/formato.js` con `Intl` (E5): fechas del glosario en hora de Bogotá; dinero en pesos (`es-CO`), redondeo solo en totales que el servidor ya manda redondeados [API 1.1].
- Simulación con MSW (E3): manejadores para `/auth/me` de cada usuario semilla, `/panel`, `/notificaciones` y un trabajo, copiados de los ejemplos de [API 3] y [API 4]. Los paquetes agregan los suyos en `src/features/<modulo>/simulacion.js`.

**Aceptación**

- Pruebas del cliente: CSRF solo en no-GET, `Idempotency-Key` solo si se pasa, 401 redirige con `volver`, 400 deja `campos`, 409 deja el mensaje, 304 → `null`.
- Prueba: `useClaveIdempotencia` devuelve la misma clave en dos reintentos del mismo diálogo y una nueva al reabrirlo.
- Prueba: `useTrabajo` deja de consultar cuando el estado es `terminado` o `fallido`.

### T7 · Notificaciones de resultado, diálogos y hojas

**Hacer** [CF regla 20], [CF heurísticas 1, 3, 5 y 9]:

- Proveedor `Notificaciones` con `notificar({mensaje, accion, alHacer})`:
  - resultado normal: 2,5 s, se cierra sola o con clic;
  - con «Deshacer»: 5 s (confirmar envío, cancelar petición, eliminar dieta o menú, desactivar cuenta, según cada paquete);
  - error: no se cierra sola; «Reintentar»; se cierra con clic o `Esc`;
  - «Ver» cuando hay algo que abrir distinto del destino;
  - descarga: «Archivo descargado · revisa tu carpeta de descargas».
- Las notificaciones se anuncian al lector de pantalla (`aria-live="polite"`; las de error, `assertive`).
- Proveedor de diálogos para abrir el Diálogo de confirmación desde cualquier pantalla (con resumen en cifras cuando mueve dinero, que arma cada paquete) [CF heurística 5].
- Hoja inferior y panel lateral reutilizables.
- Resaltado de la fila nueva o cambiada (`accion/azul-suave`) al volver a una lista: ayuda `useResaltarAlVolver(id)` [CF heurística 6].

**Aceptación**

- Pruebas de tiempos (con temporizadores simulados), de `Esc` y del foco al cerrar.

### T8 · Sesión, permisos y rutas por rol

**Hacer**

- `useSesion()` con `GET /auth/me` (clave `['acceso', 'yo']`) [API 3]. Mientras carga, pantalla de carga; con 401, al ingreso.
- `puede(codigo)` y el componente `<ConPermiso codigo="…">` para mostrar u ocultar acciones (por ejemplo, «Cancelar dieta» solo con `dietas.cancelar`, acciones reservadas al líder) [API 1.4], [MD 4 `usuario_permiso`]. Nunca preguntar por el nombre del rol (regla 15).
- Rutas con prefijo por rol: `/nutricion/…`, `/enfermeria/…`, `/contratista/…`, `/hoteleria/…`, `/docencia/…`, `/admin/…`; más `/ingreso`, `/recuperar-contrasena`, `/restablecer-contrasena` y `/cuenta` [LT 4.1]. El líder usa las rutas de su rol general (`rol_base` de `/auth/me`).
- Una ruta solo se registra para los roles que la pueden ver [LT 4.1]; una ruta de otro rol responde con la página de no encontrado (no se revela que existe, como el 404 del servidor [API 1.4]).
- `/` lleva a la pantalla de inicio del rol (`rol.pantalla_inicio` [MD 4]).
- Páginas **Sin permiso** (qué pasó, quién da el acceso, camino al inicio del rol) y **No encontrado** [CF heurística 9].
- Por cada ítem de menú, una página provisional con el título de Figma, la estructura de T5 y el nombre del paquete dueño («Esta pantalla la construye P4»), para que cada paquete la reemplace en su carpeta. Tabla de rutas propuesta en `src/rutas/README.md`, a partir de [PLAN «Pantallas, endpoints y tablas»]; los dueños pueden renombrar sus rutas por pull request a F1.
- Rutas con identificadores internos, nunca nombres, documentos ni dietas (`/enfermeria/dietas/5821`) [LT 4.4].

**Aceptación**

- Prueba por rol con MSW: el menú muestra solo los ítems del rol; una ruta de otro rol muestra No encontrado; una acción con `<ConPermiso>` aparece para el líder y no para el usuario general.
- Prueba: un usuario de Nutrición con `dietas.cancelar` ve el botón; uno sin el permiso, no [DT «Cancelar dietas»].

### T9 · Estados comunes

**Hacer**

- Componentes `Cargando`, `Vacio`, `ErrorDeCarga` (con «Reintentar» y la hora), `SinPermiso` y `PeriodoAprobado` (aviso «Periodo aprobado: los cambios van como ajuste» y acciones deshabilitadas con su nota) [LT 4.2], [CF «Decisiones de flujo de Hotelería», comidas de médicos].
- `useEstadoDeConsulta(consulta)` que elige cuál mostrar a partir de TanStack Query.
- «Actualizado a las HH:MM» para vistas que cambian durante el día [CF regla 20].

**Aceptación**

- Prueba de cada estado; la lista de [LT 15] «La pantalla coincide con su ficha» incluye los cinco.

### T10 · Ayuda

**Hacer** [CF heurística 10]:

- Panel «Ayuda» (480 px en escritorio, hoja en móvil) que se abre desde la cabecera, con tres secciones: «Guías de tus tareas» (cada guía de 3 a 5 pasos con enlace «Ir a…»), «Qué significa cada estado» (no en Docencia ni Administración TI) y «Soporte» (Mesa de ayuda TI · extensión 2200 · lunes a viernes, 7:00 a 17:00).
- El contenido de cada rol en un archivo de datos (`src/ayuda/<rol>.js`) con las guías de Figma («Panel · Ayuda · …» de cada rol), para que cada paquete corrija las suyas sin tocar el componente.
- Abre primero la guía de la pantalla actual si existe.

**Aceptación**

- Panel de cada rol igual al de Figma; se cierra con «Cerrar» y `Esc`.

### T11 · Módulo `inicio` (backend) y panel

`inicio` es un módulo **del backend**, nivel 1, que F1 escribe [LT 5.1], [PLAN «Pantallas, endpoints y tablas», fila F1]. Usa lo que deja B1 (`core.seguridad`, `core.db`, `core.tiempo`); si B1 no ha terminado, trabaja con las firmas de la guía de B1, sección 6.

**Hacer en `backend/sgda/modulos/inicio/`**

- `servicio.py`: `registrar_resumen(rol_base, funcion)` y `registrar_avisos(rol_base, funcion)`. `inicio` no importa ningún módulo: cada módulo llama a estas funciones desde su `resumen.py` [LT 5.4], [API 4].
- `GET /panel` (todos los roles): recorre los proveedores registrados para el `rol_base` del usuario y une sus bloques en el orden de registro. Si un proveedor falla, ese bloque sale con un aviso de error y los demás siguen.
- Formato de bloque (E6), igual a la Tarjeta indicador con su acción [API 4], [CF regla 11]:

```json
{
  "bloques": [
    {
      "id": "programacion.almuerzo_hoy",
      "titulo": "Almuerzo",
      "valor": "3",
      "detalle": "inconsistencias por corregir · corte 11:00",
      "tono": "atencion",
      "accion": { "texto": "Ver inconsistencias", "ruta": "/nutricion/programacion/inconsistencias?franja=12" }
    }
  ]
}
```

  `tono`: `neutro`, `atencion`, `error`, `exito`. `ruta` es interna y solo lleva identificadores. Agrega este formato a [API 4] en el mismo pull request [PLAN «Reglas», regla 3].
- `GET /notificaciones?desde=` (todos salvo `admin_ti`) [API 4 «Avisos»]:
  - cada proveedor recibe `(db, usuario, desde)` y devuelve avisos `{tipo, id, texto, en}`;
  - la respuesta trae `marca` (el instante más reciente devuelto, o `desde` si no hay nada) y `elementos` ordenados del más nuevo al más viejo;
  - sin `desde`: los avisos de las últimas 24 horas (propuesta; anótala en [API 4]);
  - `ETag` calculado con la marca y los identificadores, `Cache-Control: no-cache`; con `If-None-Match` igual, **304 sin cuerpo** [API 4];
  - los textos llevan cama, franja y producto, **nunca nombres de pacientes** (como el ejemplo de [API 4]) [LT 11.5].
- Avisos por rol [API 4]: el contratista recibe versiones publicadas, definitivas y retiradas, dietas canceladas, peticiones registradas, modificadas o canceladas y novedades; los demás, las novedades que les llegan. F1 escribe el mecanismo y un proveedor de muestra solo en pruebas; los proveedores reales son de P3, P4 y P9.
- Pruebas: registro, unión de bloques, proveedor que falla, 304 con el mismo `ETag`, `admin_ti` → 403 en `/notificaciones`.

**Hacer en el frontend**

- `Campana` en la cabecera (todos salvo Administración TI): consulta `/notificaciones?desde=<marca>` cada 25 s (entre 20 y 30) con `refetchInterval` y al volver a la pestaña (`refetchOnWindowFocus`); guarda la `marca` en memoria (no en `localStorage`, regla 17); muestra el número de avisos nuevos y la lista; cada aviso abre su registro [API 4], [DT «Avisos»].
- Lo mismo expuesto como `useAvisos()` para que P5 lo use en Por despachar.
- `PanelDeInicio`: arma la fila de Tarjetas indicador con su acción a partir de `/panel` (dos por fila en móvil; una por fila si llevan acción [CM]).

**Aceptación**

- Con MSW y con el backend real: la campana cuenta los avisos nuevos, no repite los vistos y no hace peticiones cuando la pestaña está oculta más allá de lo que hace TanStack Query por defecto (revisar `refetchIntervalInBackground: false`).

### T12 · Responsivo y accesibilidad de punta a punta

**Hacer** [LT 4.2], [CM], [CF heurísticas 7 y 9]:

- Revisar el esqueleto de cada rol en 390, 768 y 1440 px.
- Teclado: Enter envía, `Esc` cierra, «/» lleva al buscador de la pantalla, ↑ ↓ recorren filas y Enter abre el detalle; el atajo aparece en la ayuda emergente («Buscar · /»). Orden de tabulación igual al de lectura.
- Prueba automática de accesibilidad (por ejemplo, `axe` con Vitest, si se justifica la dependencia) sobre `/_componentes` y el esqueleto de cada rol.
- Preferencias por usuario sin datos personales (filtros, franja, periodo, tamaño de página) en `src/preferencias.js` con `localStorage`, con «Restablecer filtros» [CF heurística 7], [LT 4.4].

**Aceptación**

- Sin errores de `axe` de nivel A o AA; navegación completa con teclado de cada esqueleto; ningún control táctil de menos de 44 px en 390 px.

### T13 · Kit del prototipo

**Hacer** en `docs/prototipo/` [LT 4.5]:

- Copiar `convenciones-figma.md`, `convenciones-movil.md` y `figma-cambios-29nov.md`, con una nota arriba de `convenciones-figma.md` que diga que sus «Decisiones de flujo» están en parte superadas (sección 7 de esta guía).
- Una carpeta por paquete (`b2/`, `p1/` … `p11/`) con un `README.md` (lista de pantallas) y una ficha por pantalla, según [PLAN «Pantallas, endpoints y tablas»].
- Plantilla de ficha (`docs/prototipo/_plantilla.md`):

```markdown
# <Nombre de la pantalla en Figma>
- Rol y paquete:
- Figma: escritorio <enlace al nodo> · móvil <enlace al nodo>
- Imágenes: escritorio.png · movil.png
- Ruta: /<rol>/…
- Endpoints: GET … · POST … (sección del mapa de API)
- Componentes: …
- Cabecera: Horario Visible | Oculto | No aplica · Regreso: Migas | Volver | Pestaña
- Textos exactos: título, subtítulo, botones, mensajes de los diálogos y notificaciones
- Datos de ejemplo: (los de Figma; coinciden con las semillas)
- Estados: cargando · vacío · error · sin permiso · periodo aprobado · otros propios
- Navegación: de dónde se llega y a dónde lleva cada acción
- Diferencias con el prototipo: (vacío al inicio)
```

- Imágenes exportadas de Figma (escritorio y móvil) por pantalla. Prioridad: primero las pantallas de los paquetes de la fase 1 (B2, P1, P2, P3, P6), después las demás [PLAN «Orden de trabajo»].
- Ningún dato real en imágenes ni fichas (los de Figma son de ejemplo) [LT 11.5].

**Aceptación**

- Cada paquete tiene su carpeta con todas sus pantallas listadas y al menos las fichas de la fase 1 completas al día 3; el resto, antes de que su paquete empiece a integrar.

### T14 · README del frontend

**Hacer** `frontend/README.md` corto, con ejemplos que compilan:

- Cómo armar una pantalla con `Pantalla`, cabecera, migas y estados.
- Cómo consultar y guardar con TanStack Query, `cliente.js`, `useClaveIdempotencia`, `useAccionConConfirmacion`, `useTrabajo` y `erroresDeCampo`.
- Cómo mostrar u ocultar con `<ConPermiso>`; cómo registrar rutas e ítems de menú; cómo agregar manejadores de MSW.
- Cómo pedir un componente nuevo a F1.

**Aceptación**

- Un compañero arma una pantalla provisional con datos simulados siguiendo solo el README.

---

## 5. Lo que F1 publica para los demás (contrato interno)

| Pieza | Para qué |
|---|---|
| `src/components/ui/*` (20 componentes y piezas de soporte) | Toda la interfaz |
| `src/components/layout/Pantalla`, `Migas`, `Volver`, `SalirSinGuardar` | Estructura y regreso |
| `src/api/cliente.js`, `consultas.js`, `useClaveIdempotencia`, `useTrabajo`, `useAccionConConfirmacion`, `erroresDeCampo` | Datos del servidor |
| `useSesion`, `puede`, `<ConPermiso>` | Permisos |
| `notificar`, proveedor de diálogos, hoja y panel | Resultados y confirmaciones |
| `src/rutas/menus.js` y registro de rutas | Navegación |
| `src/formato.js` | Fechas y dinero |
| Backend `inicio.registrar_resumen`, `inicio.registrar_avisos` y el formato de bloque | Inicio y avisos de cada paquete |

Cambiar cualquiera de estas firmas se avisa en el canal del equipo [PLAN «Reglas», regla 3].

---

## 6. Pruebas que F1 deja hechas

| Qué | Dónde |
|---|---|
| Componentes y piezas de soporte | `frontend/src/components/**/__tests__/` |
| Cliente de la API, ayudas y formato | `frontend/src/api/__tests__/` |
| Menú, rutas y permisos por rol (con MSW) | `frontend/src/rutas/__tests__/` |
| Módulo `inicio` (contra MySQL en Docker) | `backend/pruebas/inicio/` |
| Accesibilidad automática | `frontend/src/__tests__/a11y/` |

Fuente: [LT 13.2].

---

## 7. Inconsistencias conocidas en los documentos y cómo resolverlas

| # | Qué no cuadra | Resolución |
|---|---|---|
| 7.1 | [CF «Decisiones de flujo»] dice que Enfermería solo ve su piso y su área sale de la sesión | Superado: Enfermería y Nutrición ven todos los pacientes; piso y sección son filtros de consulta [API 1.4], [DT «Censo y alcance»], [FC «Enfermería»] |
| 7.2 | [CF] dice que el envío se confirma por piso completo, sin envíos parciales | Superado: envío por sección o dieta por dieta [DT «Envíos»], [MD 16] |
| 7.3 | [CF] pide soporte PDF firmado en las contingencias y adjuntos al resolver | Superado: no hay soportes [API «Cambios frente a la versión 1»], [FC «Hotelería»] |
| 7.4 | [CF] dice que la contingencia la carga hotelería | Superado: la de envíos (PC-02) la sube el contratista [DT «Envíos»] |
| 7.5 | [CF] describe convenios con tipo, servicio y vigencia | Superado: convenio = médico + mes [DT «Convenios y médicos»], [FC «Docencia»] |
| 7.6 | [CF] «Parámetros del contrato» con «cierre de peticiones extra» en franjas | Superado: corte y ventana son del líder de Nutrición en «Reglas de franjas» [FC], [SUP S-27] |
| 7.7 | El menú de secciones tiene variantes «Contratista móvil» y «Comedor de médicos» | No se usan [CF «Alcance actual»] |
| 7.8 | El ejemplo de [LT 4.3] lleva a `/ingreso` sin volver; [CF heurística 9] pide regresar a la misma pantalla | E7 |
| 7.9 | [API 4] no da el JSON de los bloques del panel ni qué pasa sin `desde` | E6 y la propuesta de T11, anotadas en [API 4] |

Regla general: si una pantalla de Figma y [CF] no coinciden, manda Figma con [FC] (es lo más reciente, 29 nov).

---

## 8. Definición de terminado de F1

- [ ] `npm run lint`, `npm test` y `npm run build` en verde en CI; el build corre detrás del Nginx de B1 sin errores de CSP [LT 3].
- [ ] Tokens generados desde Figma (42 variables, 19 estilos) y fuentes propias.
- [ ] Los 20 componentes con sus variantes, Foco, teclado y pruebas; `/_componentes` coincide con la página 02 en 1440 y 390 px.
- [ ] Esqueleto de cada uno de los 6 roles (cabecera, menú o pestañas con sus hojas, desplegables, ayuda, campana) igual a Figma en escritorio y móvil.
- [ ] Cliente de la API con CSRF, idempotencia, 202, 400, 401, 403, 404 y 409 como dice [API 1].
- [ ] Rutas por rol con permisos; páginas de sin permiso y no encontrado.
- [ ] `inicio` responde `/panel` y `/notificaciones` como dice [API 4] (con 304), con pruebas.
- [ ] Kit del prototipo con las fichas de la fase 1 y la lista de pantallas de todos los paquetes.
- [ ] README del frontend permite a otro paquete armar su primera pantalla.
- [ ] La lista «Antes de abrir un pull request» de [LT 15] se cumple en todos los pull requests de F1.

---

## 9. Para arrancar con el agente

Texto sugerido para la primera instrucción:

> Vas a implementar el paquete F1 (base del frontend y el módulo `inicio` del backend) del SGDA siguiendo `docs/guias/paquetes/f1-base-frontend.md`. Lee primero la guía completa y las secciones marcadas «Leer antes de empezar» en su tabla 0.3. Figma es la fuente de verdad del diseño: antes de cada componente o pantalla, mira su nodo. No exportes código desde Figma y no uses valores sueltos: solo tokens y componentes. Trabaja una tarea a la vez, en orden, empezando por T1. Cada tarea termina en un pull request con pruebas, capturas en 1440 y 390 px y una descripción que cita la fuente de cada decisión. Las restricciones de la sección 2 no se negocian. Si llegas a una decisión de la sección 3 sin respuesta, o a algo que ningún documento dice, detente y pregúntame. Ahora haz T0 y dime qué necesitas que te responda.

Ciclo de cada tarea: el agente lee las fuentes y el nodo de Figma → propone en tres a cinco líneas lo que va a hacer → quien supervisa aprueba o corrige → el agente implementa con pruebas → corre `lint`, `test` y `build` → abre el pull request con capturas → revisión con [LT 15] y Figma.
