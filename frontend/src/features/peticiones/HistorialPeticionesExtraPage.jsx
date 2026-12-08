import { Pantalla } from '../../components/layout/index.js';
import { Seccion } from '../../components/ui/index.js';
import { Campana } from '../inicio/index.js';
import { ConsultaPeticiones } from './ConsultaPeticiones.jsx';

const TITULO = 'Historial de peticiones extra';

/**
 * Historial de peticiones extra (Enfermería, Nutrición y Hotelería) — ficha
 * `docs/prototipo/p4/historial-peticiones-extra.md`. Cabecera: horario NoAplica · migas.
 * Consulta por rango de fechas (con tope) y abre el detalle de cada petición.
 */
export function HistorialPeticionesExtraPage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;
  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual ?? `/${rolBase}/historiales/peticiones`}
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
        <ConsultaPeticiones
          vistaId="historial-peticiones"
          modo="rango"
          rutaDetalle={(id) => `/${rolBase}/peticiones/${id}`}
        />
      </Seccion>
    </Pantalla>
  );
}
