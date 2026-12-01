import { Link } from 'react-router';
import estilos from './Pestana.module.css';

export function Pestana({ texto, a, activo = false, alHacerClic, className = '' }) {
  const clase =
    `${estilos.pestana} ${activo ? estilos.activo : ''} texto-leyenda-fuerte ${className}`.trim();

  if (a && !alHacerClic) {
    return (
      <Link to={a} aria-current={activo ? 'page' : undefined} className={clase}>
        {texto}
      </Link>
    );
  }

  return (
    <button
      type="button"
      aria-current={activo ? 'page' : undefined}
      onClick={alHacerClic}
      className={clase}
    >
      {texto}
    </button>
  );
}
