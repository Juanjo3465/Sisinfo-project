import { CampoTexto, Selector } from '../../components/ui/index.js';
import { useFranjasPacientes } from './api.js';
import estilos from './Programacion.module.css';

export function FiltroFechaFranja({ fecha, franjaId, alCambiar }) {
  const franjas = useFranjasPacientes(fecha);
  const opciones = (franjas.data ?? []).map((f) => ({ valor: String(f.id), etiqueta: f.nombre }));
  return (
    <div className={estilos.filtros}>
      <CampoTexto
        etiqueta="Fecha"
        tipo="date"
        valor={fecha}
        alCambiar={(valor) => alCambiar({ fecha: valor, franjaId: '' })}
        mostrarAyuda={false}
      />
      <Selector
        etiqueta="Franja"
        valor={franjaId}
        placeholder={franjas.isLoading ? 'Cargando franjas…' : 'Elige una franja'}
        opciones={opciones}
        alCambiar={(valor) => alCambiar({ fecha, franjaId: valor })}
        mostrarAyuda={false}
      />
    </div>
  );
}
