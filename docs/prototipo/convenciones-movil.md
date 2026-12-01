# Convenciones de la versión móvil · SGDA

Archivo: Sisinfo project (https://www.figma.com/design/bOAz7k8hh6OarFr0jTgcZw/Sisinfo-project), página 01, sección «08 · Móvil».
Creado el 16 nov 2026. Complementa `claude/convenciones-figma.md`: todo lo que dice ese documento (sistema de diseño, glosario, datos de ejemplo, flujos, heurísticas) vale también en móvil. Aquí solo va lo propio de móvil. Cuando los dos difieran en algo de móvil, manda este.

## Alcance
- Desde el 16 nov el MVP completo tiene versión móvil. Esto reemplaza la decisión del 12 nov («solo escritorio»).
- Un compañero empezó la sección 08 con 33 pantallas armadas a mano. Se rehicieron con componentes, variables y estilos del sistema, y sus pantallas se borraron. También se borraron las que estaban fuera del MVP: las 5 de Médico, Recepción · Escanear y Contratista · Sin conexión.
- Cada pantalla móvil sale de su pantalla de escritorio. Mismos textos, datos de ejemplo y flujo; solo cambia la distribución. Toda pantalla nueva o cambiada en escritorio se pasa también a móvil.

## Entrada a la versión móvil
- El Ingreso de escritorio (00 · Acceso) tiene, debajo de «Simular en el prototipo», el grupo «Ver en el prototipo» con el chip punteado «Ver versión móvil», que abre el Ingreso móvil (16 nov). Es un control de prototipo permitido, como los accesos directos por rol.

## Tamaño
- Ancho 390 px (iPhone 14/15), alto mínimo 844 px. Las pantallas crecen con el contenido y en el prototipo se desplazan.
- Contenido con 16 px a los lados (espacio/16) y 24 px arriba y abajo (espacio/24).

## Organización de la sección 08 · Móvil
- Subsecciones en el mismo orden que escritorio: 00 · Acceso, 01 · Nutrición clínica, 02 · Enfermería y Urgencias, 03 · Contratista · producción, 04 · Hotelería, 05 · Docencia, 06 · Administración TI, 07 · Cuenta (todos los roles) y 08 · Notificaciones de resultado (todos los roles).
- Dentro de cada subsección, las mismas filas con rótulo que en escritorio, el mismo orden del flujo, overlays a 40 px a la derecha de su pantalla, 160 px entre pantallas, 120 px de margen interno y 200 px entre filas y entre subsecciones.
- Nombres: «Móvil · » + el nombre de la pantalla de escritorio. Los paneles y desplegables se llaman «Hoja · …».

## Navegación
- Cabecera: Pase con Dispositivo=Móvil y la misma variante de Horario que en escritorio. La sesión ocupa el espacio libre y se corta con puntos suspensivos si no cabe. Ayuda, Mi cuenta y Salir no van en la cabecera; están en «Más».
- Barra de pestañas abajo (componente Barra de pestañas, una variante por rol), fija al desplazar, con la pestaña de la sección actual en Activo:
  - Nutrición: Programación · Peticiones · Historiales · Más
  - Enfermería: Dietas · Peticiones · Historiales · Más
  - Contratista: Por despachar · Historial · Más
  - Hotelería: Periodo · Médicos · Archivos · Más
  - Docencia: Convenios · Historiales · Más
  - Administración TI: Inicio · Usuarios · Roles · Más
  - Cuenta usa la barra de Hotelería con «Más» activo.
- «Historiales» y «Médicos» abren su hoja (antes desplegables). «Más» abre la hoja «Más · rol» con las secciones que no caben y, al final, Ayuda, Mi cuenta y Salir. En Hotelería: Periodos de liquidación, Reportes, Parámetros del contrato e Historiales. En Administración TI: Historiales.
- Regreso: igual que la regla 19 de escritorio. Migas de pan o «← Volver» arriba del título; «Cancelar» al pie en formularios; las hojas y los diálogos se cierran con su botón.

## Cómo se adapta el contenido
- Lo que va lado a lado en escritorio se apila: secciones, titular y acciones, columnas de formulario.
- Botones del titular y del pie: uno debajo del otro, a todo el ancho, con la acción primaria primero.
- Tablas → componente Fila de lista. Título con los primeros datos cortos de la fila, detalle con el resto, ícono de estado si lo había, y como valor la acción de la fila («Ver detalle», «Corregir»). Toda la fila abre lo mismo que la acción.
  - Filas resaltadas: Resaltada (oro suave, novedad o cambio), Seleccionada (azul suave, nueva o abierta) y Error (rojo suave, fila por corregir; variante agregada el 16 nov).
  - Tablas jerárquicas (Por despachar): cada piso es una fila; el piso abierto muestra debajo sus dietas y peticiones como filas sangradas, con su botón «Confirmar envío del piso 4» al final.
- Tarjetas indicador: dos por fila. Si llevan acción (regla 11), una por fila a todo el ancho para que la acción no se corte.
- Riel de pasos: se queda horizontal; los nombres de los pasos pueden ir en dos líneas.
- Chips de filtro y de selección: en filas que saltan de línea.
- Gráficas de barras: etiqueta arriba, pista de 12 px a todo el ancho y valor debajo a la derecha.
- Paneles laterales (Corregir fila, Ayuda, Columnas de la plantilla) y desplegables (Historiales, Médicos) → hoja inferior de 390 px con esquinas superiores redondeadas (radio/hoja). Los paneles que en escritorio van dentro de la pantalla (p. ej. Corregir inconsistencia) se muestran abajo, sobre el velo.
- Diálogos de confirmación: 358 px de ancho, centrados. Si los botones no caben en una línea, la confirmación pasa debajo (el componente lo hace solo desde el 16 nov).
- Notificaciones: hasta 358 px de ancho; el mensaje salta de línea si no cabe.
- Áreas táctiles: todo lo que se toca mide al menos 44 px de alto (regla 06). En móvil, Acción en línea, Chip y Campo de texto llevan alto mínimo 44 px; Pestaña y Fila de lista miden 64 px.
- Hojas: todas llevan «Cerrar» arriba a la derecha (acción Cerrar). En móvil no existe «sacar el mouse», así que Historiales y Médicos también lo tienen.

## Revisión del 16 nov (heurísticas y estándares)
Se revisaron 106 pantallas y 78 superpuestas. Resultado: 0 colores sin variable, 0 textos sin estilo, 0 textos de menos de 12 px, 0 enlaces hacia escritorio, 0 elementos que se salen de la pantalla, 0 controles de menos de 44 px, una sola acción primaria habilitada por pantalla y ninguna palabra fuera del glosario. Se corrigieron 19 diálogos, 34 notificaciones, 74 campos aplastados, 207 áreas táctiles, 2 listas abiertas, las barras de «Usuarios activos por rol» y los indicadores con acción del inicio de Hotelería. Las únicas pantallas sin «← Volver» ni «Cancelar» son variantes de una raíz de pestaña (Por despachar con el piso 4 abierto, Franjas, Usuarios con el usuario nuevo), que la pestaña activa ya cubre (regla 19).

## Componentes móviles (página 02)
- Pestaña: Estado Normal, Activo (regla superior azul de 3 px y texto azul) y Foco. Propiedad Texto. Mínimo 64 px de alto.
- Barra de pestañas: una variante por rol, con hasta 3 secciones y «Más».
- Fila de lista: Estado Normal, Resaltada, Seleccionada, Error y Foco. Propiedades: Título, Detalle, Valor, Ícono (cambio de instancia: Estado de la comida o Ícono) y los interruptores Mostrar detalle, Mostrar valor, Mostrar ícono y Mostrar flecha. Mínimo 64 px.
- Pase Dispositivo=Móvil (ya existía): desde el 16 nov la sesión ocupa el espacio libre y se corta con puntos suspensivos.
- Se reutilizan Botón, Campo de texto, Chip, Aviso, Tarjeta indicador, Miga, Zona de carga, Ícono, Estado de la comida, Notificación y Diálogo de confirmación.
- La regla 27 «Móvil (390 px)» de la Documentación de la página 02 resume esto.

## Pendientes
- Las hojas se abren como superpuestas centradas. En Figma hay que elegir «Abajo en el centro» en la posición de la superpuesta de cada hoja (no se puede desde el código).
- Para desarrollo: botones del pie fijos al desplazar en formularios largos; gestos (deslizar para cerrar la hoja); teclado numérico en campos de cantidad y documento.
