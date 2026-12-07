import { Pantalla } from '../../components/layout/index.js';
import { Campana } from '../inicio/index.js';
import { ListaConvenios } from './ListaConvenios.jsx';

export function MedicosConveniosPage({ propsPantalla, mesInicial }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual ?? '/hoteleria/medicos/convenios'}
      horario="NoAplica"
      migas={[
        { texto: 'Inicio', a: menu?.inicio ?? '/hoteleria/periodo' },
        { texto: 'Médicos y convenios' },
      ]}
      titulo="Médicos y convenios"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <ListaConvenios
        modo="hoteleria"
        rutaDetalleBase="/hoteleria/medicos/convenios"
        mesInicial={mesInicial}
      />
    </Pantalla>
  );
}
