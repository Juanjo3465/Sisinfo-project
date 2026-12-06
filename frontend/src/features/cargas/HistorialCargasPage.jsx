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
  const [filtros, setFiltros] = useState({
    tipo: '',
    q: '',
    estado: '',
    tardia: '',
    desde: '',
    hasta: '',
    pagina: 1,
  });
  const rangoInvalido = Boolean(filtros.desde && filtros.hasta && filtros.desde > filtros.hasta);
  const consulta = useCargas(
    {
      tipo: filtros.tipo,
      q: filtros.q || undefined,
      estado: filtros.estado,
      tardia: filtros.tardia || undefined,
      desde: filtros.desde,
      hasta: filtros.hasta,
      pagina: filtros.pagina,
      tamano: TAMANO,
    },
    { habilitado: Boolean(config) && !rangoInvalido }
  );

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
