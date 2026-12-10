import { useState } from 'react';
import { Link } from 'react-router';
import { Pantalla } from '../../components/layout/index.js';
import { Chip, Seccion, Selector, Tabla, useEstadoDeConsulta } from '../../components/ui/index.js';
import { formatearFechaCorta, formatearFechaHora } from '../../formato.js';
import { guardarFiltrosVista, leerPreferencias } from '../../preferencias.js';
import { Campana } from '../inicio/index.js';
import { useHistorialReportes, usePeriodosReporte } from './api.js';
import { BotonExportar } from './BotonExportar.jsx';
import { etiquetaMomento, etiquetaTipo } from './formatoReportes.js';
import estilos from './Reportes.module.css';

const VISTA_HISTORIAL = 'historial-reportes';
const TITULO = 'Historial de reportes';
const TAMANO = 25;

const TIPOS = [
  { valor: '', etiqueta: 'Todos' },
  { valor: 'desempeno', etiqueta: 'Desempeño' },
  { valor: 'liquidacion', etiqueta: 'Liquidación' },
];

/**
 * Historial de reportes guardados [API 14], ficha `docs/prototipo/p11/historial-reportes.md`.
 * Filtros `tipo` y `periodo_id` (recordados); lista paginada de la más reciente a la
 * más antigua; «Descargar» exporta la lista con los mismos filtros (`/reportes/exportar`).
 */
export function HistorialReportesPage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;
  const [filtros, setFiltros] = useState(
    () => leerPreferencias().filtrosPorVista?.[VISTA_HISTORIAL] ?? { tipo: '', periodo_id: '' }
  );
  const [pagina, setPagina] = useState(1);
  const periodos = usePeriodosReporte();
  const listaPeriodos =
    periodos.data?.elementos ?? (Array.isArray(periodos.data) ? periodos.data : []);
  const nombrePeriodo = (id) => listaPeriodos.find((p) => p.id === id)?.nombre;

  const consultaFiltros = {
    tipo: filtros.tipo || undefined,
    periodo_id: filtros.periodo_id || undefined,
  };
  const consulta = useHistorialReportes({ ...consultaFiltros, pagina, tamano: TAMANO });
  const estado = useEstadoDeConsulta(consulta, {
    mensajeCargando: 'Cargando reportes guardados…',
    tituloVacio: 'Sin reportes guardados',
    detalleVacio:
      'Los reportes se guardan al cerrar y aprobar cada periodo. Cambia los filtros o vuelve más tarde.',
  });

  const cambiar = (clave, valor) => {
    const siguientes = { ...filtros, [clave]: valor };
    setFiltros(siguientes);
    setPagina(1);
    guardarFiltrosVista(VISTA_HISTORIAL, siguientes);
  };

  const datos = consulta.data;
  const totalPaginas = datos ? Math.max(1, Math.ceil(datos.total / (datos.tamano || TAMANO))) : 1;
  const textoPeriodo = (r) =>
    r.periodo_id
      ? (nombrePeriodo(r.periodo_id) ?? 'Periodo')
      : `${formatearFechaCorta(r.desde)} a ${formatearFechaCorta(r.hasta)}`;
  const rutaDetalle = (r) => `/${rolBase ?? 'hoteleria'}/reportes/${r.id}`;

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual ?? '/hoteleria/historiales/reportes'}
      horario="NoAplica"
      titulo={TITULO}
      migas={[
        { texto: 'Inicio', a: menu?.inicio ?? '/' },
        { texto: 'Historiales' },
        { texto: TITULO },
      ]}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <Seccion titulo={TITULO}>
        <div className={estilos.filtros}>
          <Selector
            etiqueta="Tipo"
            valor={filtros.tipo}
            alCambiar={(v) => cambiar('tipo', v)}
            opciones={TIPOS}
          />
          <Selector
            etiqueta="Periodo"
            valor={String(filtros.periodo_id ?? '')}
            alCambiar={(v) => cambiar('periodo_id', v)}
            placeholder="Todos"
            opciones={listaPeriodos.map((p) => ({ valor: String(p.id), etiqueta: p.nombre }))}
          />
          <BotonExportar
            ruta="/reportes/exportar"
            filtros={consultaFiltros}
            texto="Descargar"
            nombreArchivo="historial-reportes"
          />
        </div>
        {estado.listo ? (
          <Tabla
            columnas={[
              { clave: 'tipo', titulo: 'Reporte', render: (r) => etiquetaTipo(r.tipo) },
              { clave: 'periodo', titulo: 'Periodo', render: textoPeriodo },
              { clave: 'momento', titulo: 'Momento', render: (r) => etiquetaMomento(r.momento) },
              {
                clave: 'generado_en',
                titulo: 'Generado',
                render: (r) => formatearFechaHora(r.generado_en),
              },
              {
                clave: 'vigente',
                titulo: 'Estado',
                render: (r) => (
                  <Chip
                    tipo={r.vigente ? 'EnLinea' : 'Filtro'}
                    texto={r.vigente ? 'Vigente' : 'Reemplazado'}
                  />
                ),
              },
              {
                clave: 'ver',
                titulo: 'Acción',
                render: (r) => (
                  <Link to={rutaDetalle(r)} className={estilos.enlace}>
                    Ver{' '}
                    <span
                      className={estilos.oculto}
                    >{`${etiquetaTipo(r.tipo)} ${textoPeriodo(r)}`}</span>
                  </Link>
                ),
              },
            ]}
            filas={datos.elementos}
            paginacion={{ pagina, totalPaginas, tamano: TAMANO }}
            alCambiarPagina={setPagina}
            mapearAMovil={(r) => ({
              titulo: `${etiquetaTipo(r.tipo)} · ${textoPeriodo(r)}`,
              detalle: `${etiquetaMomento(r.momento)} · ${formatearFechaHora(r.generado_en)}`,
              valor: r.vigente ? 'Vigente' : 'Reemplazado',
              a: rutaDetalle(r),
            })}
          />
        ) : (
          estado.elemento
        )}
      </Seccion>
    </Pantalla>
  );
}
