import { CargaConResultado, SUBTIPOS_CONTINGENCIA } from '../cargas/index.js';

// PC-02 (envíos): el contratista sube el formato que anotó sin conexión [API 9]. El
// lector y la revisión son de B2 y P8; aquí solo se limita al subtipo de envíos.
const SUBTIPO_ENVIOS = SUBTIPOS_CONTINGENCIA.filter((s) => s.valor === 'pc02');

export function ContingenciaEnviosPage({ propsPantalla }) {
  return (
    <CargaConResultado
      propsPantalla={propsPantalla}
      tipo="contingencia"
      titulo="Contingencia de envíos"
      destino="/contratista/historial"
      subtipos={SUBTIPO_ENVIOS}
    />
  );
}
