import { Icono } from '../Icono/Icono.jsx';
import estilos from './Aviso.module.css';

const CONFIG_TIPO = {
  Atencion: { icono: 'Advertencia', clase: estilos.atencion, rol: 'status', etiqueta: 'Atención' },
  Error: { icono: 'Error', clase: estilos.error, rol: 'alert', etiqueta: 'Error' },
  Info: { icono: 'Informacion', clase: estilos.info, rol: 'status', etiqueta: 'Información' },
};

export function Aviso({ titulo, detalle, tipo = 'Info', children, className = '' }) {
  const cfg = CONFIG_TIPO[tipo] ?? CONFIG_TIPO.Info;

  return (
    <div role={cfg.rol} className={`${estilos.aviso} ${cfg.clase} ${className}`.trim()}>
      <div className={estilos.icono}>
        <Icono tipo={cfg.icono} tamano={24} />
      </div>
      <div className={estilos.contenido}>
        {titulo ? <p className={`${estilos.titulo} texto-cuerpo-fuerte`}>{titulo}</p> : null}
        {detalle ? <p className={`${estilos.detalle} texto-secundario`}>{detalle}</p> : null}
        {children}
      </div>
    </div>
  );
}
