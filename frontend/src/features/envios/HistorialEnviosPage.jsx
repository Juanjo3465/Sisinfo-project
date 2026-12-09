import { Pantalla } from '../../components/layout/index.js';
import { Seccion } from '../../components/ui/index.js';
import { Campana } from '../inicio/index.js';
import { ConsultaEnvios } from './ConsultaEnvios.jsx';

const TITULO = 'Historial de envíos';

/**
 * Historial de envíos del contratista y de Hotelería [API 9], ficha
 * `docs/prototipo/p5/historial-envios.md`. Cabecera: horario NoAplica · migas.
 */
export function HistorialEnviosPage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;
  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual ?? `/${rolBase}/historial`}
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
        <ConsultaEnvios rutaDetalle={(id) => `/${rolBase}/envios/${id}`} />
      </Seccion>
    </Pantalla>
  );
}
