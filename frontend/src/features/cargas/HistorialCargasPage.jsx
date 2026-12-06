import { useState } from 'react';
import { AvisoSinPermiso } from '../../components/ui/index.js';
import { useCargas } from './api.js';
import { FiltrosCargas } from './FiltrosCargas.jsx';
import { PantallaCargas } from './PantallaCargas.jsx';
import { TablaCargas } from './TablaCargas.jsx';
import { HISTORIAL_POR_ROL } from './tipos.js';

const TAMANO = 25;

/**
 * Historial de cargas de Nutrición, Hotelería y Docencia: cada rol ve los tipos que le tocan
 * y abre «Ver revisión» en su propia ruta. Sin fechas, el servidor muestra los últimos 15 días.
 */
export function HistorialCargasPage({ propsPantalla }) {
  const config = HISTORIAL_POR_ROL[propsPantalla.rolBase];
  const [filtros, setFiltros] = useState({ tipo: '', estado: '', desde: '', hasta: '', pagina: 1 });
  const consulta = useCargas({
    tipo: filtros.tipo,
    estado: filtros.estado,
    desde: filtros.desde,
    hasta: filtros.hasta,
    pagina: filtros.pagina,
    tamano: TAMANO,
  });

  return (
    <PantallaCargas
      propsPantalla={propsPantalla}
      titulo={propsPantalla.titulo}
      migas={[
        { texto: 'Inicio', a: propsPantalla.menu?.inicio ?? '/' },
        { texto: 'Historiales' },
        { texto: propsPantalla.titulo },
      ]}
    >
      {config ? (
        <>
          <FiltrosCargas tipos={config.tipos} valores={filtros} alCambiar={setFiltros} />
          <p className="texto-secundario">
            Sin fechas se muestran las cargas de los últimos 15 días.
          </p>
          <TablaCargas
            consulta={consulta}
            rutaRevision={config.rutaRevision}
            pagina={filtros.pagina}
            alCambiarPagina={(pagina) => setFiltros({ ...filtros, pagina })}
            tamano={TAMANO}
          />
        </>
      ) : (
        <AvisoSinPermiso />
      )}
    </PantallaCargas>
  );
}
