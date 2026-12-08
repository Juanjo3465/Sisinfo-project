import { Pantalla } from '../../components/layout/index.js';
import { Campana } from '../inicio/index.js';
import { ConsultaComidasMedicos } from './ConsultaComidasMedicos.jsx';

export function ComidasMedicosPage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual="/hoteleria/medicos/comidas"
      horario="Oculto"
      migas={[
        { texto: 'Médicos', a: '/hoteleria/medicos/convenios' },
        { texto: 'Comidas de médicos' },
      ]}
      titulo="Comidas de médicos"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <ConsultaComidasMedicos />
    </Pantalla>
  );
}
