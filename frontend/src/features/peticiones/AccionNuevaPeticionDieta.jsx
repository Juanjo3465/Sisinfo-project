import { useNavigate } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Boton } from '../../components/ui/index.js';

const ROLES_QUE_PIDEN = new Set(['enfermeria', 'nutricion']);

function codigoCama(cama) {
  return cama && typeof cama === 'object' ? cama.codigo : (cama ?? null);
}

/**
 * Botón «Nueva petición extra» en el slot de acciones de `DetalleDieta` (P3). El paciente
 * viaja en el estado de navegación, nunca en la URL (Ley 1581).
 */
export function AccionNuevaPeticionDieta({ dieta, rolBase }) {
  const { puede } = useSesion();
  const navegar = useNavigate();
  if (!ROLES_QUE_PIDEN.has(rolBase) || !puede('peticiones.registrar')) return null;
  const paciente = {
    id: dieta.paciente.id,
    nombre: dieta.paciente.nombre,
    cama: codigoCama(dieta.cama),
    seccion: dieta.seccion,
  };
  return (
    <Boton
      tipo="Secundario"
      texto="Nueva petición extra"
      alHacerClic={() => navegar(`/${rolBase}/peticiones/nueva`, { state: { paciente } })}
    />
  );
}
