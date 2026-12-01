import { Link } from 'react-router';
import estilos from './ItemNavegacion.module.css';

export function ItemNavegacion({
  texto,
  a,
  tipo = 'Enlace',
  activo = false,
  abierto = false,
  alHacerClic,
  className = '',
  ...props
}) {
  const clase =
    `${estilos.item} ${activo ? estilos.activo : ''} texto-secundario-fuerte ${className}`.trim();

  if (tipo === 'Desplegable' || !a) {
    return (
      <button
        type="button"
        aria-expanded={tipo === 'Desplegable' ? abierto : undefined}
        aria-current={activo ? 'page' : undefined}
        onClick={alHacerClic}
        className={clase}
        {...props}
      >
        <span>{texto}</span>
        {tipo === 'Desplegable' ? <span aria-hidden="true">▾</span> : null}
      </button>
    );
  }

  return (
    <Link to={a} aria-current={activo ? 'page' : undefined} className={clase} {...props}>
      {texto}
    </Link>
  );
}
