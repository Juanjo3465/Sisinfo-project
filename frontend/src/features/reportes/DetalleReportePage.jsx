import { useParams } from 'react-router';
import { Pantalla } from '../../components/layout/index.js';
import { Aviso, ParesClaveValor, Seccion, useEstadoDeConsulta } from '../../components/ui/index.js';
import { formatearFechaHora, formatearFechaLarga } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import { useDetalleReporte } from './api.js';
import { etiquetaMomento, etiquetaTipo } from './formatoReportes.js';
import { AvisoFuentesPendientes, PanelDesempeno } from './PanelesReporte.jsx';
import estilos from './Reportes.module.css';

const TITULO = 'Detalle del reporte';

/**
 * Un reporte guardado con sus cifras (`GET /reportes/{id}`, [API 14]). El desempeño se
 * muestra con el mismo panel de Reportes; la liquidación la presenta P10.
 */
export function DetalleReportePage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;
  const { id } = useParams();
  const valido = /^\d+$/.test(id ?? '');
  const consulta = useDetalleReporte(valido ? id : null);
  const estado = useEstadoDeConsulta(
    valido ? consulta : { isError: true, error: { estado: 404 } },
    {
      mensajeCargando: 'Cargando el reporte…',
      tituloNoEncontrado: 'Reporte no encontrado',
      detalleNoEncontrado: 'El reporte no existe o ya no está disponible.',
    }
  );
  const reporte = consulta.data;
  const historial = `/${rolBase ?? 'hoteleria'}/historiales/reportes`;

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual ?? historial}
      horario="NoAplica"
      titulo={TITULO}
      migas={[
        { texto: 'Inicio', a: menu?.inicio ?? '/' },
        { texto: 'Historial de reportes', a: historial },
        { texto: TITULO },
      ]}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      {estado.listo ? (
        <>
          <Seccion titulo={`${etiquetaTipo(reporte.tipo)} · ${etiquetaMomento(reporte.momento)}`}>
            <ParesClaveValor
              pares={[
                {
                  clave: 'Rango',
                  valor: `${formatearFechaLarga(reporte.desde)} a ${formatearFechaLarga(reporte.hasta)}`,
                },
                { clave: 'Generado', valor: formatearFechaHora(reporte.generado_en) },
                {
                  clave: 'Estado',
                  valor: reporte.vigente ? 'Vigente' : 'Reemplazado por uno posterior',
                },
              ]}
            />
          </Seccion>
          {reporte.tipo === 'desempeno' && reporte.datos ? (
            <>
              <AvisoFuentesPendientes fuentes={reporte.datos.fuentes_pendientes} />
              <PanelDesempeno datos={reporte.datos} />
            </>
          ) : (
            <Aviso
              tipo="Info"
              titulo="Vista no disponible"
              detalle="El detalle de este tipo de reporte se consulta en Periodos de liquidación."
              className={estilos.bloque}
            />
          )}
        </>
      ) : (
        estado.elemento
      )}
    </Pantalla>
  );
}
