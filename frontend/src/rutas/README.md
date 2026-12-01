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
- `/nutricion/configuracion` (P2 · requiere permiso `configuracion.editar_nutricion`)
- `/nutricion/historiales/dietas` (P3)
- `/nutricion/historiales/peticiones` (P4)
- `/nutricion/historiales/versiones` (P3)
- `/nutricion/historiales/cargas` (B2)

## Enfermería y Urgencias (`/enfermeria/*`)

- `/enfermeria/dietas` (P3)
- `/enfermeria/peticiones` (P4)
- `/enfermeria/historiales/dietas` (P3)
- `/enfermeria/historiales/peticiones` (P4)

## Contratista (`/contratista/*`)

- `/contratista/despacho` (P5)
- `/contratista/historial` (P5)
- `/contratista/contingencia` (P5)

## Hotelería (`/hoteleria/*`)

- `/hoteleria/periodo` (P9)
- `/hoteleria/medicos/comidas` (P7)
- `/hoteleria/medicos/convenios` (P6)
- `/hoteleria/archivos` (B2)
- `/hoteleria/periodos` (P10)
- `/hoteleria/reportes` (P11)
- `/hoteleria/parametros` (P2)
- `/hoteleria/historiales/dietas` (P3)
- `/hoteleria/historiales/peticiones` (P4)
- `/hoteleria/historiales/envios` (P5)
- `/hoteleria/historiales/cargas` (B2)
- `/hoteleria/historiales/ajustes` (P9)
- `/hoteleria/historiales/reportes` (P11)

## Docencia (`/docencia/*`)

- `/docencia/convenios` (P6)
- `/docencia/festivos` (P6 · requiere permiso `festivos.editar`)
- `/docencia/historiales/convenios` (P6)
- `/docencia/historiales/cargas` (B2)

## Administración TI (`/admin/*`)

- `/admin/inicio` (P1)
- `/admin/usuarios` (P1)
- `/admin/roles` (P1)
- `/admin/historiales/usuarios` (P1)
