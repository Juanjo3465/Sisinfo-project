import { Tabla } from '../../components/ui/index.js';
import { filaDieta } from './textos.js';

export function TablaDietas({
  dietas,
  conFecha = false,
  verSalud = true,
  paginacion,
  alCambiarPagina,
}) {
  const columnas = [
    ...(conFecha ? [{ clave: 'fecha', titulo: 'Fecha' }] : []),
    { clave: 'cama', titulo: 'Cama' },
    { clave: 'paciente', titulo: 'Paciente' },
    ...(conFecha ? [{ clave: 'seccion', titulo: 'Sección' }] : []),
    { clave: 'dieta', titulo: 'Dieta' },
    { clave: 'prioridad', titulo: 'Prioridad' },
    { clave: 'adicionales', titulo: 'Adicionales' },
    ...(verSalud
      ? [
          { clave: 'observaciones', titulo: 'Observaciones' },
          { clave: 'restricciones', titulo: 'Restricciones' },
        ]
      : []),
    { clave: 'cambio', titulo: 'Cambio' },
    { clave: 'estado', titulo: 'Estado' },
  ];
  return (
    <Tabla
      columnas={columnas}
      filas={dietas.map((d) => filaDieta(d, { conFecha }))}
      paginacion={paginacion}
      alCambiarPagina={alCambiarPagina}
      mapearAMovil={(fila) => ({
        titulo: `${fila.cama} · ${fila.paciente}`,
        detalle: [fila.dieta, fila.adicionales, fila.prioridad].filter(Boolean).join(' · '),
        valor: fila.estado,
      })}
    />
  );
}
