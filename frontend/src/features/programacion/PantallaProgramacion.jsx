import { Pantalla } from '../../components/layout/index.js';
import { Campana } from '../inicio/index.js';

export function PantallaProgramacion({ propsPantalla, children, ...resto }) {
  return (
    <Pantalla
      {...propsPantalla}
      slotCampana={<Campana rolBase={propsPantalla.rolBase} />}
      {...resto}
    >
      {children}
    </Pantalla>
  );
}
