import { ConsultaDietas } from './ConsultaDietas.jsx';
import { PantallaProgramacion } from './PantallaProgramacion.jsx';

export function HistorialDietasPage({ propsPantalla }) {
  return (
    <PantallaProgramacion
      propsPantalla={propsPantalla}
      titulo={propsPantalla.titulo}
      migas={[
        { texto: 'Inicio', a: propsPantalla.menu?.inicio ?? '/' },
        { texto: 'Historiales' },
        { texto: propsPantalla.titulo },
      ]}
    >
      <ConsultaDietas rolBase={propsPantalla.rolBase} />
    </PantallaProgramacion>
  );
}
