import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router';
import { ItemNavegacion } from '../ItemNavegacion/ItemNavegacion.jsx';
import estilos from './MenuSecciones.module.css';

export function MenuSecciones({ items = [], rutaActual = '', className = '' }) {
  const [abiertoId, setAbiertoId] = useState(null);
  const temporizadorRef = useRef(null);
  const contenedorRef = useRef(null);

  useEffect(() => {
    const alPresionar = (e) => {
      if (e.key === 'Escape') setAbiertoId(null);
    };
    const alHacerClicFuera = (e) => {
      if (contenedorRef.current && !contenedorRef.current.contains(e.target)) {
        setAbiertoId(null);
      }
    };
    window.addEventListener('keydown', alPresionar);
    document.addEventListener('mousedown', alHacerClicFuera);
    return () => {
      window.removeEventListener('keydown', alPresionar);
      document.removeEventListener('mousedown', alHacerClicFuera);
      clearTimeout(temporizadorRef.current);
    };
  }, []);

  const cancelarCierre = () => clearTimeout(temporizadorRef.current);
  const programarCierre = () => {
    clearTimeout(temporizadorRef.current);
    temporizadorRef.current = setTimeout(() => setAbiertoId(null), 300);
  };

  return (
    <nav
      ref={contenedorRef}
      aria-label="Secciones"
      className={`${estilos.menu} ${className}`.trim()}
    >
      <ul className={estilos.lista}>
        {items.map((item) => {
          const esDesplegable = Array.isArray(item.subitems) && item.subitems.length > 0;
          const estaAbierto = abiertoId === item.id;
          const activo = item.a
            ? rutaActual === item.a || (item.a !== '/' && rutaActual.startsWith(`${item.a}/`))
            : item.subitems?.some((sub) => rutaActual.startsWith(sub.a));

          return (
            <li
              key={item.id}
              className={estilos.elemento}
              onMouseEnter={esDesplegable ? cancelarCierre : undefined}
              onMouseLeave={esDesplegable ? programarCierre : undefined}
            >
              <ItemNavegacion
                texto={item.texto}
                a={esDesplegable ? undefined : item.a}
                tipo={esDesplegable ? 'Desplegable' : 'Enlace'}
                activo={activo}
                abierto={estaAbierto}
                alHacerClic={() => setAbiertoId(estaAbierto ? null : item.id)}
              />
              {esDesplegable && estaAbierto ? (
                <ul className={estilos.sublista}>
                  {item.subitems.map((sub) => (
                    <li key={sub.a}>
                      <Link
                        to={sub.a}
                        onClick={() => setAbiertoId(null)}
                        className={`${estilos.subenlace} texto-secundario`}
                      >
                        {sub.texto}
                      </Link>
                    </li>
                  ))}
                </ul>
              ) : null}
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
