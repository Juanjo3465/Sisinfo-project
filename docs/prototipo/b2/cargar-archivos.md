# Cargar archivos (listas y censos)

- **Rol y paquete:** Nutrición clínica · B2
- **Figma:** escritorio https://www.figma.com/design/bOAz7k8hh6OarFr0jTgcZw/Sisinfo-project?node-id=86-1967 · móvil https://www.figma.com/design/bOAz7k8hh6OarFr0jTgcZw/Sisinfo-project?node-id=633-10595
- **Imágenes:** escritorio.png · movil.png (pendiente exportar PNG)
- **Ruta:** `/nutricion/cargas/nueva`
- **Endpoints:** POST /api/v1/cargas, GET /api/v1/trabajos/{id} (API 5)
- **Componentes:** Pantalla, RielPasos, CampoTexto, ZonaCarga, Boton, Aviso, Notificacion
- **Cabecera:** Horario Visible · Regreso: Volver / Cancelar
- **Textos exactos:** Cargar archivos, Fecha de servicio, Franja, Elegir archivo, Revisar archivo
- **Datos de ejemplo:** Datos sintéticos del prototipo (coinciden con las semillas de B1)
- **Estados:** cargando (202 progreso) · error (400/409) · sin permiso · periodo en revisión (carga tardía)
- **Navegación:** Desde Programación de hoy; al validar lleva a Revisar carga
- **Diferencias con el prototipo:** (vacío al inicio)
