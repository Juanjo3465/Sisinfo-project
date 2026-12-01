import { Link } from 'react-router';
import estilos from './FilaLista.module.css';

const CLASE_ESTADO = {
  Normal: estilos.normal,
  Resaltada: estilos.resaltada,
  Seleccionada: estilos.seleccionada,
  Error: estilos.error,
};

export function FilaLista({
  titulo,
  detalle,
  valor,
  mostrarDetalle = true,
  mostrarValor = true,
  mostrarIcono = false,
  mostrarFlecha = true,
  icono,
  estado = 'Normal',
  a,
  alHacerClic,
  className = '',
}) {
  const claseEstado = CLASE_ESTADO[estado] ?? estilos.normal;
  const contenido = (
    <>
      {mostrarIcono && icono ? <span className={estilos.icono}>{icono}</span> : null}
      <span className={estilos.centro}>
        <span className={`${estilos.titulo} texto-cuerpo-fuerte`}>{titulo}</span>
        {mostrarDetalle && detalle ? (
          <span className={`${estilos.detalle} texto-secundario`}>{detalle}</span>
        ) : null}
      </span>
      <span className={estilos.derecha}>
        {mostrarValor && valor ? (
          <span className={`${estilos.valor} texto-secundario-fuerte`}>{valor}</span>
        ) : null}
        {mostrarFlecha ? (
          <span aria-hidden="true" className={estilos.flecha}>
            ›
          </span>
        ) : null}
      </span>
    </>
  );

  if (a) {
    return (
      <Link to={a} className={`${estilos.fila} ${claseEstado} ${className}`.trim()}>
        {contenido}
      </Link>
    );
  }

  return (
    <button
      type="button"
      onClick={alHacerClic}
      className={`${estilos.fila} ${claseEstado} ${className}`.trim()}
    >
      {contenido}
    </button>
  );
}
