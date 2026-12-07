import { Pantalla } from '../../components/layout/index.js';
import { Campana, PanelDeInicio } from '../inicio/index.js';
import { ListaConvenios } from './ListaConvenios.jsx';

export function ConveniosMesPage({ propsPantalla, mesInicial }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual ?? '/docencia/convenios'}
      horario="NoAplica"
      migas={[{ texto: 'Convenios del mes' }]}
      titulo="Convenios del mes"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <PanelDeInicio />
      <ListaConvenios
        modo="docencia"
        rutaDetalleBase="/docencia/convenios"
        mesInicial={mesInicial}
      />
    </Pantalla>
  );
}
