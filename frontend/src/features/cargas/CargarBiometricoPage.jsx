import { CargaConResultado } from './CargaConResultado.jsx';

export function CargarBiometricoPage({ propsPantalla }) {
  return (
    <CargaConResultado
      propsPantalla={propsPantalla}
      tipo="biometrico"
      titulo="Cargar reporte del biométrico"
      destino="/hoteleria/archivos"
    />
  );
}
