import { useNavigate } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import { Seccion } from '../../components/ui/index.js';
import { Campana } from '../inicio/index.js';
import { ConsultaPeticiones } from './ConsultaPeticiones.jsx';

/**
 * Peticiones extra (Enfermería y Nutrición) — ficha `docs/prototipo/p4/peticiones-extra.md`.
 * Cabecera: horario Oculto, regreso por pestaña (sin migas). El botón de alta solo aparece
 * con `peticiones.registrar`; quien solo consulta ve la lista sin acciones de escritura.
 */
export function PeticionesExtraPage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;
  const base = rutaActual ?? `/${rolBase}/peticiones`;
  const navegar = useNavigate();
  const { puede } = useSesion();

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={base}
      horario="Oculto"
      titulo="Peticiones extra"
      accionPrimaria={
        puede('peticiones.registrar')
          ? { texto: 'Nueva petición extra', alHacerClic: () => navegar(`${base}/nueva`) }
          : undefined
      }
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <Seccion titulo="Peticiones extra">
        <ConsultaPeticiones vistaId="peticiones-extra" rutaDetalle={(id) => `${base}/${id}`} />
      </Seccion>
    </Pantalla>
  );
}
