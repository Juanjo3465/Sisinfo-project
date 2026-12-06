import { useState } from 'react';
import { useNavigate } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Boton } from '../../components/ui/index.js';
import { useCargas } from './api.js';
import { FiltrosCargas } from './FiltrosCargas.jsx';
import { PantallaCargas } from './PantallaCargas.jsx';
import { TablaCargas } from './TablaCargas.jsx';
import { HISTORIAL_POR_ROL } from './tipos.js';

const TAMANO = 25;
const TIPOS_DE_HOTELERIA = ['biometrico', 'contingencia'];

/** Archivos que sube Hotelería (biométrico y contingencias) y accesos a sus cargas. */
export function ArchivosCargadosPage({ propsPantalla }) {
  const navegar = useNavigate();
  const { puede } = useSesion();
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
      tipo: filtros.tipo || undefined,
      tipos: filtros.tipo ? undefined : TIPOS_DE_HOTELERIA.join(','),
      q: filtros.q || undefined,
      estado: filtros.estado,
      tardia: filtros.tardia || undefined,
      desde: filtros.desde,
      hasta: filtros.hasta,
      pagina: filtros.pagina,
      tamano: TAMANO,
    },
    { habilitado: !rangoInvalido }
  );

  const puedeBiometrico = puede('cargas.biometrico');
  const puedeContingencia = puede('cargas.contingencia_hoteleria');

  return (
    <PantallaCargas
      propsPantalla={propsPantalla}
      titulo="Archivos cargados"
      accionPrimaria={
        puedeBiometrico
          ? {
              texto: 'Cargar reporte del biométrico',
              alHacerClic: () => navegar('/hoteleria/archivos/biometrico'),
            }
          : undefined
      }
      accionesSecundarias={
        puedeContingencia ? (
          <Boton
            tipo="Secundario"
            texto="Cargar formato de contingencia"
            alHacerClic={() => navegar('/hoteleria/archivos/contingencia')}
          />
        ) : null
      }
    >
      <FiltrosCargas tipos={TIPOS_DE_HOTELERIA} valores={filtros} alCambiar={setFiltros} />
      <TablaCargas
        consulta={consulta}
        rutaRevision={HISTORIAL_POR_ROL.hoteleria.rutaRevision}
        pagina={filtros.pagina}
        alCambiarPagina={(pagina) => setFiltros({ ...filtros, pagina })}
        tamano={TAMANO}
      />
    </PantallaCargas>
  );
}
