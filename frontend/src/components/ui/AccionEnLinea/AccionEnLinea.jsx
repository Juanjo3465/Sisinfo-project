import { Link } from 'react-router';
import estilos from './AccionEnLinea.module.css';

export function AccionEnLinea({
  texto,
  a,
  alHacerClic,
  deshabilitado = false,
  nombreAccesible,
  className = '',
  ...props
}) {
  if (a && !deshabilitado) {
    return (
      <Link
        to={a}
        aria-label={nombreAccesible}
        className={`${estilos.accion} texto-secundario-fuerte ${className}`.trim()}
        {...props}
      >
        {texto}
      </Link>
    );
  }

  return (
    <button
      type="button"
      disabled={deshabilitado}
      onClick={alHacerClic}
      aria-label={nombreAccesible}
      className={`${estilos.accion} texto-secundario-fuerte ${className}`.trim()}
      {...props}
    >
      {texto}
    </button>
  );
}
