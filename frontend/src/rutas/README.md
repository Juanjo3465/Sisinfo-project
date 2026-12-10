# Tabla de rutas propuesta · SGDA

Las rutas usan únicamente prefijos de rol e identificadores internos (nunca nombres, cédulas ni historias clínicas).
Cada paquete dueño reemplaza la `PaginaProvisional` correspondiente por su vista en `src/features/<modulo>/`.

## Rutas públicas y de cuenta (P1)

- `/ingreso` · Ingreso al sistema
- `/recuperar-contrasena` · Recuperar contraseña
- `/restablecer-contrasena` · Restablecer contraseña
- `/cuenta` · Mi cuenta (autenticado)

## Nutrición clínica (`/nutricion/*`)

- `/nutricion/programacion` (P3)
- `/nutricion/peticiones` (P4)
- `/nutricion/peticiones/nueva` y `/nutricion/peticiones/:id` (P4 · nueva requiere `peticiones.registrar`; detalle, `peticiones.consultar`)
- `/nutricion/configuracion` (P2 · requiere permiso `configuracion.editar_nutricion`)
- `/nutricion/historiales/dietas` (P3)
- `/nutricion/historiales/peticiones` (P4)
- `/nutricion/historiales/versiones` (P3)
- `/nutricion/historiales/cargas` (B2)
- `/nutricion/cargas/nueva` y `/nutricion/cargas/:id` (B2 · cargar y revisar; nueva requiere `programacion.cargar`)

## Enfermería y Urgencias (`/enfermeria/*`)

- `/enfermeria/dietas` (P3)
- `/enfermeria/peticiones` (P4)
- `/enfermeria/peticiones/nueva` y `/enfermeria/peticiones/:id` (P4 · igual que Nutrición)
- `/enfermeria/historiales/dietas` (P3)
- `/enfermeria/historiales/peticiones` (P4)

## Contratista (`/contratista/*`)

- `/contratista/despacho` (P5)
- `/contratista/historial` (P5)
- `/contratista/contingencia` (P5)
- `/contratista/peticiones/:id` (P4 · detalle desde Por despachar y avisos; marca la vista)

## Hotelería (`/hoteleria/*`)

- `/hoteleria/periodo` (P9)
- `/hoteleria/medicos/comidas` (P7)
- `/hoteleria/medicos/convenios` (P6)
- `/hoteleria/archivos` (B2)
- `/hoteleria/archivos/biometrico` y `/hoteleria/archivos/contingencia` (B2 · requieren `cargas.biometrico` y `cargas.contingencia_hoteleria`)
- `/hoteleria/cargas/:id` (B2 · revisar carga)
- `/hoteleria/periodos` (P10)
- `/hoteleria/reportes` (P11 · requiere `reportes.consultar`)
- `/hoteleria/reportes/:id` (P11 · detalle de un reporte guardado, desde el historial; `reportes.consultar`)
- `/hoteleria/parametros` (P2)
- `/hoteleria/historiales/dietas` (P3)
- `/hoteleria/historiales/peticiones` (P4)
- `/hoteleria/peticiones/:id` (P4 · detalle de solo lectura)
- `/hoteleria/historiales/envios` (P5)
- `/hoteleria/historiales/cargas` (B2)
- `/hoteleria/historiales/ajustes` (P9)
- `/hoteleria/historiales/reportes` (P11 · requiere `reportes.consultar`)

## Docencia (`/docencia/*`)

- `/docencia/convenios` (P6)
- `/docencia/festivos` (P6 · requiere permiso `festivos.editar`)
- `/docencia/historiales/convenios` (P6)
- `/docencia/historiales/cargas` (B2)
- `/docencia/cargas/:id` (B2 · revisar carga)

## Administración TI (`/admin/*`)

- `/admin/inicio` (P1)
- `/admin/usuarios` (P1)
- `/admin/roles` (P1)
- `/admin/historiales/usuarios` (P1)

## Cómo reemplazar una pantalla provisional

1. Agrega la ruta a `rutasPorRol.js` (con `permiso` si la ruta lo pide y `rutaMenu` si debe marcar otra opción del menú, como las rutas con `:id`).
2. Exporta la vista desde el `index.js` de tu módulo y regístrala en `vistas.js` (`'/ruta': MiVista`).
3. La vista recibe `propsPantalla` (sesión, menú, ruta activa, horario, salir y tema) y lo pasa a `Pantalla`.
