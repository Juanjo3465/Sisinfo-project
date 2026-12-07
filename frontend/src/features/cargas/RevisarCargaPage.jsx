import { useNavigate, useParams } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Boton, Vacio } from '../../components/ui/index.js';
import { useCarga } from './api.js';
import { PanelRevisarCarga } from './PanelRevisarCarga.jsx';
import { PantallaCargas } from './PantallaCargas.jsx';
import { permisoDeCarga, seDescarta } from './tipos.js';

const VOLVER_POR_ROL = {
  nutricion: '/nutricion/historiales/cargas',
  hoteleria: '/hoteleria/archivos',
  docencia: '/docencia/historiales/cargas',
};

/**
 * Revisar carga: la usan Nutrición, Hotelería y Docencia. Quien tiene el permiso del tipo
 * corrige, acepta y aplica; quien solo lee (Hotelería con lectura global) ve sin acciones.
 */
export function RevisarCargaPage({ propsPantalla }) {
  const navegar = useNavigate();
  const { puede } = useSesion();
  const { id } = useParams();
  const numero = Number(id);
  const cargaId = Number.isInteger(numero) && numero > 0 ? numero : null;
  const carga = useCarga(cargaId);
  const volver = VOLVER_POR_ROL[propsPantalla.rolBase] ?? propsPantalla.menu?.inicio ?? '/';

  const datos = carga.data;
  const puedeOperar = datos ? puede(permisoDeCarga(datos.tipo, datos.subtipo)) : false;

  return (
    <PantallaCargas propsPantalla={propsPantalla} titulo="Revisar carga" destinoVolver={volver}>
      {cargaId ? (
        <PanelRevisarCarga
          cargaId={cargaId}
          puedeOperar={puedeOperar}
          puedeDescartar={puedeOperar && datos ? seDescarta(datos.tipo) : false}
          slotPublicar={
            <Boton
              texto="Publicar"
              deshabilitado
              notaDeshabilitado="La publicación se hace desde Programación de hoy"
            />
          }
          alDescartada={() => navegar(volver)}
        />
      ) : (
        <Vacio titulo="Carga no encontrada" detalle="El enlace no corresponde a una carga." />
      )}
    </PantallaCargas>
  );
}
