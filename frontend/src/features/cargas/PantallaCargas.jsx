import { Pantalla } from '../../components/layout/index.js';
import { Campana } from '../inicio/index.js';

/**
 * Marco común de las pantallas de `cargas`. `propsPantalla` lo arma `RutasSgda` (sesión, menú,
 * ruta activa, horario, salir, tema); aquí solo se suma la campana de avisos.
 */
export function PantallaCargas({ propsPantalla, children, ...resto }) {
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
