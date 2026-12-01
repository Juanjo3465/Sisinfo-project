import { Pestana } from '../Pestana/Pestana.jsx';
import estilos from './BarraPestanas.module.css';

export function BarraPestanas({ pestanas = [], rutaActual = '', alAbrirHoja, className = '' }) {
  return (
    <nav aria-label="Navegación móvil" className={`${estilos.barra} ${className}`.trim()}>
      {pestanas.map((p) => {
        const activo = p.a
          ? rutaActual === p.a || (p.a !== '/' && rutaActual.startsWith(`${p.a}/`))
          : Boolean(p.activo);

        return (
          <Pestana
            key={p.id ?? p.texto}
            texto={p.texto}
            a={p.alAbrir ? undefined : p.a}
            activo={activo}
            alHacerClic={p.alAbrir ? () => alAbrirHoja?.(p.id) : undefined}
          />
        );
      })}
    </nav>
  );
}
