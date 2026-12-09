import { useParams } from 'react-router';
import { Pantalla } from '../../components/layout/index.js';
import { ParesClaveValor, Seccion, useEstadoDeConsulta } from '../../components/ui/index.js';
import { formatearFechaCorta, formatearHora } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import { etiquetaModo, etiquetaOrigen, useEnvio } from './api.js';

const TITULO = 'Detalle del envío';

/**
 * Detalle de un envío [API 9] en `/contratista/envios/:id` y `/hoteleria/envios/:id`:
 * qué incluye, quién y cuándo lo confirmó, y si fue tardío.
 */
export function DetalleEnvioPage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;
  const { id } = useParams();
  const consulta = useEnvio(id);
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: () => false,
    tituloVacio: 'Sin datos',
    detalleVacio: 'No se encontró el envío.',
  });
  const volver = `/${rolBase}/historial`;
  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual ?? `/${rolBase}/envios/${id}`}
      horario="NoAplica"
      titulo={TITULO}
      migas={[
        { texto: 'Inicio', a: menu?.inicio ?? '/' },
        { texto: 'Historial de envíos', a: volver },
        { texto: TITULO },
      ]}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      {!estado.listo ? (
        estado.elemento
      ) : (
        <>
          <Seccion titulo="Envío">
            <ParesClaveValor
              pares={[
                { clave: 'Fecha', valor: formatearFechaCorta(consulta.data.fecha) },
                { clave: 'Franja', valor: consulta.data.franja?.nombre ?? '—' },
                { clave: 'Piso', valor: consulta.data.servicio?.nombre ?? '—' },
                { clave: 'Sección', valor: consulta.data.seccion?.nombre ?? 'Piso completo' },
                { clave: 'Modo', valor: etiquetaModo(consulta.data.modo) },
                { clave: 'Origen', valor: etiquetaOrigen(consulta.data.origen) },
                { clave: 'Tardío', valor: consulta.data.tardio ? 'Sí' : 'No' },
                {
                  clave: 'Confirmado por',
                  valor: `${consulta.data.confirmado_por?.nombre ?? '—'} · ${formatearHora(consulta.data.confirmado_en)}`,
                },
              ]}
            />
          </Seccion>
          <Seccion titulo="Qué incluye">
            <ParesClaveValor
              pares={[
                { clave: 'Dietas', valor: String(consulta.data.elementos?.dietas?.length ?? 0) },
                {
                  clave: 'Observaciones',
                  valor: String(consulta.data.elementos?.observaciones?.length ?? 0),
                },
                {
                  clave: 'Peticiones extra',
                  valor: String(consulta.data.elementos?.peticiones?.length ?? 0),
                },
              ]}
            />
          </Seccion>
        </>
      )}
    </Pantalla>
  );
}
