import { Fragment } from 'react';
import { Link } from 'react-router';
import estilos from './Miga.module.css';

export function Miga({
  items = [],
  alVolver,
  destinoVolver,
  nombreOrigen,
  textoVolver = 'Volver',
  className = '',
}) {
  if (alVolver || destinoVolver) {
    const etiqueta = nombreOrigen ? `← Volver a ${nombreOrigen}` : `← ${textoVolver}`;
    return (
      <nav aria-label="Regreso" className={`${estilos.nav} ${className}`.trim()}>
        {alVolver ? (
          <button
            type="button"
            onClick={alVolver}
            className={`${estilos.volver} texto-secundario-fuerte`}
          >
            {etiqueta}
          </button>
        ) : (
          <Link to={destinoVolver} className={`${estilos.volver} texto-secundario-fuerte`}>
            {etiqueta}
          </Link>
        )}
      </nav>
    );
  }

  return (
    <nav aria-label="Migas de pan" className={`${estilos.nav} ${className}`.trim()}>
      <ol className={estilos.lista}>
        {items.map((item, idx) => {
          const esUltimo = idx === items.length - 1 || item.actual;
          return (
            <Fragment key={item.a ?? item.texto}>
              <li className={estilos.item}>
                {esUltimo || !item.a ? (
                  <span
                    aria-current={esUltimo ? 'page' : undefined}
                    className="texto-secundario-fuerte"
                  >
                    {item.texto}
                  </span>
                ) : (
                  <Link to={item.a} className={`${estilos.enlace} texto-secundario`}>
                    {item.texto}
                  </Link>
                )}
              </li>
              {!esUltimo ? (
                <li aria-hidden="true" className={`${estilos.separador} texto-secundario`}>
                  ›
                </li>
              ) : null}
            </Fragment>
          );
        })}
      </ol>
    </nav>
  );
}
