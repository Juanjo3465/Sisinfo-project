import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';
import { useEstadoDeConsulta } from '../../components/ui/EstadosComunes/EstadosComunes.jsx';
import { TarjetaIndicador } from '../../components/ui/TarjetaIndicador/TarjetaIndicador.jsx';
import estilos from './PanelDeInicio.module.css';

const TONO_MAPA = {
  neutro: 'Neutro',
  atencion: 'Atencion',
  error: 'Error',
  exito: 'Exito',
};

export function PanelDeInicio() {
  const consulta = useQuery({
    queryKey: ['inicio', 'panel'],
    queryFn: () => api('/panel'),
  });

  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.bloques || d.bloques.length === 0,
    tituloVacio: 'Sin indicadores disponibles',
    detalleVacio: 'No hay bloques registrados para este rol.',
  });

  if (!estado.listo) return estado.elemento;

  return (
    <section aria-label="Resumen de inicio" className={estilos.rejilla}>
      {consulta.data.bloques.map((b) => (
        <TarjetaIndicador
          key={b.id}
          titulo={b.titulo}
          valor={b.valor}
          detalle={b.detalle}
          tono={TONO_MAPA[b.tono] ?? 'Neutro'}
          accion={b.accion ? { texto: b.accion.texto, a: b.accion.ruta } : undefined}
        />
      ))}
    </section>
  );
}
