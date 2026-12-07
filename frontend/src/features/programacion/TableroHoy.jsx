import { TarjetaIndicador, useEstadoDeConsulta } from '../../components/ui/index.js';
import { formatearHora } from '../../formato.js';
import { useProgramacionHoy } from './api.js';
import { ESTADOS_TABLERO } from './textos.js';
import estilos from './Programacion.module.css';

function detalleDe(franja) {
  const partes = [];
  if (franja.corte) partes.push(`Corte ${formatearHora(franja.corte)}`);
  const listas = franja.cargas.length;
  partes.push(listas === 1 ? '1 lista' : `${listas} listas`);
  if (franja.inconsistencias) partes.push(`${franja.inconsistencias} filas por corregir`);
  if (franja.version) partes.push(`versión ${franja.version.numero}`);
  return partes.join(' · ');
}

function accionDe(franja, alElegir) {
  const porCorregir = franja.cargas.find((c) => c.estado === 'por_corregir');
  if (porCorregir) {
    return {
      texto: 'Revisar inconsistencias',
      a: `/nutricion/cargas/${porCorregir.id}`,
      nombreAccesible: `Revisar inconsistencias de ${franja.nombre}`,
    };
  }
  return {
    texto: 'Ver franja',
    alHacerClic: () => alElegir(franja.id),
    nombreAccesible: `Ver franja ${franja.nombre}`,
  };
}

export function TableroHoy({ alElegir }) {
  const consulta = useProgramacionHoy();
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (datos) => !datos.franjas.length,
    tituloVacio: 'Sin franjas hoy',
    detalleVacio: 'No hay franjas de pacientes configuradas para hoy.',
  });
  if (!estado.listo) return estado.elemento;
  return (
    <section aria-label="Estado de hoy" className={estilos.tablero}>
      {consulta.data.franjas.map((franja) => {
        const info = ESTADOS_TABLERO[franja.estado] ?? { texto: franja.estado, tono: 'Neutro' };
        return (
          <TarjetaIndicador
            key={franja.id}
            titulo={franja.nombre}
            valor={info.texto}
            tono={info.tono}
            detalle={detalleDe(franja)}
            accion={accionDe(franja, (id) => alElegir(consulta.data.fecha, id))}
          />
        );
      })}
    </section>
  );
}
