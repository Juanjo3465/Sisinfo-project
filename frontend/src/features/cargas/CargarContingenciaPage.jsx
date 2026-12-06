import { CargaConResultado } from './CargaConResultado.jsx';

export function CargarContingenciaPage({ propsPantalla }) {
  return (
    <CargaConResultado
      propsPantalla={propsPantalla}
      tipo="contingencia"
      titulo="Cargar formato de contingencia"
      destino="/hoteleria/archivos"
    />
  );
}
