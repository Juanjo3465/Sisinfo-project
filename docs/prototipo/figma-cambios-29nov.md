# Cambios en Figma del 29 nov 2026 (modelo v1.6.1 · API v2.6.1)

Archivo: Sisinfo project (página 01). Complementa `claude/convenciones-figma.md` y `claude/convenciones-movil.md`; mismas reglas de diseño. Hecho en escritorio y en 08 · Móvil.

## Nutrición clínica
- Menú (componente Menú de secciones, Rol=Nutrición clínica): ítem **Configuración** entre Peticiones extra e Historiales. En móvil va en la hoja «Más · Nutrición clínica».
- **Cargar archivos**: un archivo por carga, cuatro archivos (listas de hospitalización y urgencias, censo de hospitalización y censo de urgencias en .xls), fecha de servicio (una fecha de un periodo en revisión crea una carga tardía) y franja.
- Fila nueva **4 · Listas de Dinámica y configuración**:
  1. **Revisar carga · lista del almuerzo**: la lista real (combinaciones que cobran la que más vale, NTC, dos registros de la cama 91002, NVO, adicionales detectados), aviso de error y de atención, «Publicar v5» deshabilitado. Se llega desde el Historial de cargas.
  2. **Panel / Hoja · Corregir dieta no reconocida**, con «Recordar para las próximas cargas / Solo en esta carga».
  3. **Equivalencias de textos** (líder edita).
  4. **Configuración · Reglas de franjas** (corte 30 min, ventana de dietas, reglas de peticiones) y **Editar reglas de franja**.
  5. **Configuración · Prioridad**: criterios en orden (Niños, Adultos mayores, Maternidad, UCI, Urgencias) y secciones con prioridad. Chips Reglas · Prioridad · Equivalencias de textos.
  6. **Detalle de la dieta** con «Ver ficha del paciente» y «Cancelar dieta» (Alerta) + **Diálogo · Cancelar dieta** (motivo). Se llega desde la primera fila del Historial de dietas.
  7. **Ficha del paciente**: datos, prioridad, dieta y restricciones de hoy e historial de consumo.

## Enfermería y Urgencias
- Sesión sin piso fijo («Enfermería y Urgencias · D. Suárez») en escritorio y móvil.
- **Ficha del paciente** (fila 1), enlazada desde «Ver ficha del paciente» en el Detalle de la dieta.

## Contratista
- **Detalle de la dieta**: dieta que se cobra, texto de la lista, observaciones de la franja, restricciones y adicionales.
- Por despachar: botón «Descargar lista».
- Menú: ítem **Contingencia de envíos** (en móvil, en «Más»). Fila nueva **3 · Contingencia de envíos** con **Cargar contingencia de envíos (PC-02)**, ejemplo de carga tardía del 28 oct que cierra el envío sin confirmar.

## Hotelería
- Parámetros del contrato: chips Dietas y menús · Franjas · Impuestos · Contrato; **Dietas y menús** con códigos, precio por tiempo de comida, NTC, NVO e «Incremento de precios»; **Franjas** de pacientes (con el corte de Nutrición en solo lectura) y de médicos; Nueva y Editar franja sin «cierre de peticiones extra»; pantallas nuevas **Incremento de precios**, **Impuestos**, **Contrato** (presupuesto por vigencia) y **Nuevo contrato**.
- **Detalle del periodo 16–31 oct (en revisión)**: sección «Datos tardíos» (biométrico incluido con 16 novedades cerradas solas y 2 nuevas; PC-02 del contratista por incluir) con «Cargar reporte del biométrico» y «Cargar formato de contingencia».
- **Cargar formato de contingencia**: sin PDF firmado (no hay soportes); la de envíos la sube el contratista.
- **Bandeja de novedades**: chip «Cerradas por carga tardía · 16».

## Docencia
- Convenio = médico + mes: **Convenios de noviembre 2026** (cupos del mes por comida, menú, fines de semana), **Detalle**, **Editar** y **Nuevo convenio** (mes, tipo de menú, fines de semana y festivos, cupo del mes por comida; sin tipo de convenio ni vigencia).
- **Cargar Excel de convenios** con «Mes del archivo» y «Qué hace» (novedades o reemplazar el mes).
- Menú: ítem **Festivos** (en móvil, en «Más») y pantalla **Calendario de festivos** (líder).

## Administración TI
- **Nuevo usuario** (y «eligiendo rol»): «Permisos adicionales (opcional) · Puede cancelar dietas», solo para Nutrición clínica.
- **Roles y permisos**: un rol líder por cada rol (salvo Administración TI) y Enfermería con alcance «Todos los pacientes».

## Móvil
- Todas las pantallas nuevas y cambiadas tienen su versión «Móvil · …» (hojas y diálogos incluidos), con la barra de pestañas en la sección que corresponde. Los enlaces de prototipo de las pantallas móviles apuntan solo a pantallas móviles.

## Pendiente
- En Figma, elegir «Abajo en el centro» como posición de las hojas nuevas (no se puede desde el código).
- Revisar a ojo las pantallas móviles regeneradas (se armaron automáticamente desde escritorio): Detalle del periodo, Dietas y menús y Detalle de la dieta del contratista son las más largas.
- Los datos de ejemplo de precios (factura de octubre) y el contrato nuevo son provisionales hasta tener la oferta del contrato 2026-2030 (S-22).
