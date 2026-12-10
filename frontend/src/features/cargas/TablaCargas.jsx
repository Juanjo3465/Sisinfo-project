import { AccionEnLinea, Tabla, useEstadoDeConsulta } from '../../components/ui/index.js';
import { formatearFechaHora } from '../../formato.js';
import { ESTADOS_CARGA, etiquetaTipoCarga } from './tipos.js';

/**
 * Lista de cargas con acción «Ver revisión». `consulta` es el resultado de `useCargas`;
 * `rutaRevision` es la base de la pantalla Revisar carga del rol (`/nutricion/cargas`).
 */
export function TablaCargas({ consulta, rutaRevision, pagina, alCambiarPagina, tamano }) {
  const estado = useEstadoDeConsulta(consulta, {
    tituloVacio: 'Sin cargas',
    detalleVacio: 'No hay cargas con estos filtros.',
  });
  if (!estado.listo) return estado.elemento;

  const datos = consulta.data;
  const filas = datos.elementos.map((c) => ({
    id: c.id,
    archivo: c.archivo?.nombre ?? '—',
    tipo: etiquetaTipoCarga(c.tipo, c.subtipo),
    estado: ESTADOS_CARGA[c.estado] ?? c.estado,
    cargada_por: c.cargada_por?.nombre ?? '—',
    cargada_en: formatearFechaHora(c.cargada_en),
    filas: `${c.filas_leidas} (${c.filas_con_error} con error)`,
    tardia: c.tardia ? 'Tardía' : '',
  }));

  const columnas = [
    { clave: 'archivo', titulo: 'Archivo' },
    { clave: 'tipo', titulo: 'Tipo' },
    { clave: 'estado', titulo: 'Estado' },
    { clave: 'cargada_por', titulo: 'Cargada por' },
    { clave: 'cargada_en', titulo: 'Fecha' },
    { clave: 'filas', titulo: 'Filas' },
    { clave: 'tardia', titulo: 'Tardía' },
    {
      clave: 'acciones',
      titulo: 'Acciones',
      render: (fila) => (
        <AccionEnLinea
          texto="Ver revisión"
          a={`${rutaRevision}/${fila.id}`}
          nombreAccesible={`Ver revisión de ${fila.archivo}`}
        />
      ),
    },
  ];

  return (
    <Tabla
      columnas={columnas}
      filas={filas}
      paginacion={{
        pagina,
        totalPaginas: Math.max(1, Math.ceil((datos.total ?? 0) / tamano)),
        tamano,
      }}
      alCambiarPagina={alCambiarPagina}
      mapearAMovil={(fila) => ({
        titulo: fila.archivo,
        detalle: `${fila.tipo} · ${fila.estado}`,
        valor: fila.cargada_en,
        a: `${rutaRevision}/${fila.id}`,
      })}
    />
  );
}
