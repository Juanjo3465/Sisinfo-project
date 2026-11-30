import { Icono } from '../Icono/Icono.jsx';
import estilos from './EstadoComida.module.css';

const ESTADOS = {
  Programada: { icono: 'Programada', texto: 'Programada', clase: estilos.programada },
  Enviada: { icono: 'Enviada', texto: 'Enviada', clase: estilos.enviada },
  Consumida: { icono: 'Exito', texto: 'Consumida', clase: estilos.consumida },
  Novedad: { icono: 'Advertencia', texto: 'Novedad', clase: estilos.novedad },
  Cambio: { icono: 'Cambio', texto: 'Cambió', clase: estilos.cambio },
};

export function EstadoComida({ estado = 'Programada', tamano = 'S', className = '' }) {
  const cfg = ESTADOS[estado] ?? ESTADOS.Programada;
  const medidaIcono = tamano === 'L' ? 24 : 18;
  const claseTexto = tamano === 'L' ? 'texto-cuerpo-fuerte' : 'texto-etiqueta';

  return (
    <span className={`${estilos.estado} ${cfg.clase} ${className}`.trim()}>
      <Icono tipo={cfg.icono} tamano={medidaIcono} />
      <span className={claseTexto}>{cfg.texto}</span>
    </span>
  );
}
