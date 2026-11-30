import { AccionEnLinea } from '../AccionEnLinea/AccionEnLinea.jsx';
import estilos from './TarjetaIndicador.module.css';

const CLASE_TONO = {
  Neutro: estilos.neutro,
  Atencion: estilos.atencion,
  Error: estilos.error,
  Exito: estilos.exito,
};

const TEXTO_TONO = {
  Neutro: '',
  Atencion: 'Atención',
  Error: 'Requiere corrección',
  Exito: 'Al día',
};

export function TarjetaIndicador({
  titulo,
  valor,
  detalle,
  tono = 'Neutro',
  accion,
  className = '',
}) {
  const claseTono = CLASE_TONO[tono] ?? estilos.neutro;
  const etiquetaTono = TEXTO_TONO[tono];

  return (
    <article
      className={`${estilos.tarjeta} ${claseTono} ${accion ? estilos.conAccion : ''} ${className}`.trim()}
    >
      <div className={estilos.cabecera}>
        <span className={`${estilos.titulo} texto-etiqueta`}>{titulo}</span>
        {etiquetaTono ? (
          <span className={`${estilos.tonoTexto} texto-leyenda-fuerte`}>{etiquetaTono}</span>
        ) : null}
      </div>
      <div className={`${estilos.valor} texto-cifra`}>{valor}</div>
      {detalle ? <p className={`${estilos.detalle} texto-secundario`}>{detalle}</p> : null}
      {accion ? (
        <div className={estilos.accion}>
          <AccionEnLinea
            texto={accion.texto}
            a={accion.a}
            alHacerClic={accion.alHacerClic}
            nombreAccesible={accion.nombreAccesible}
          />
        </div>
      ) : null}
    </article>
  );
}
