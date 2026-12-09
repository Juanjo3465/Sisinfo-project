import { useState } from 'react';
import { useNavigate } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Aviso, Seccion } from '../../components/ui/index.js';
import { useFranjas } from './api.js';
import { FormularioCarga } from './FormularioCarga.jsx';
import { PanelRevisarCarga } from './PanelRevisarCarga.jsx';
import { PantallaCargas } from './PantallaCargas.jsx';
import { SUBTIPOS_CONTINGENCIA, TIPOS_CARGA, permisoDeCarga } from './tipos.js';

// Hotelería sube las contingencias de dietas (PC-01) y de comidas de médicos (PC-03);
// la de envíos (PC-02) la sube el contratista.
const SUBTIPOS_DE_HOTELERIA = SUBTIPOS_CONTINGENCIA.filter((s) => s.valor !== 'pc02');

/**
 * Subida y resultado en la misma pantalla (biométrico y contingencia): al validar aparece
 * «Resultado de validación» con la revisión de la carga y «Aplicar carga».
 */
export function CargaConResultado({
  propsPantalla,
  tipo,
  titulo,
  destino,
  subtipos = SUBTIPOS_DE_HOTELERIA,
}) {
  const navegar = useNavigate();
  const { puede } = useSesion();
  const franjas = useFranjas();
  const [carga, setCarga] = useState(null);
  const requiereFranja = TIPOS_CARGA[tipo]?.campos?.includes('franja_id');

  return (
    <PantallaCargas propsPantalla={propsPantalla} titulo={titulo} destinoVolver={destino}>
      {franjas.isError && requiereFranja ? (
        <Aviso
          tipo="Error"
          titulo="No se pudieron cargar las franjas"
          detalle="Intenta recargar la página o revisa la conexión."
        />
      ) : null}
      <FormularioCarga
        tipo={tipo}
        franjas={franjas.data ?? []}
        subtipos={subtipos}
        alTerminar={setCarga}
        alCancelar={() => navegar(destino)}
      />
      {carga ? (
        <Seccion titulo="Resultado de validación">
          <PanelRevisarCarga
            cargaId={carga.id}
            puedeOperar={puede(permisoDeCarga(carga.tipo, carga.subtipo))}
            alAplicada={() => navegar(destino)}
          />
        </Seccion>
      ) : null}
    </PantallaCargas>
  );
}
