import estilos from './RielPasos.module.css';

export function RielPasos({ pasos = [], pasoActual = 0, className = '' }) {
  return (
    <ol aria-label="Pasos del proceso" className={`${estilos.riel} ${className}`.trim()}>
      {pasos.map((paso, idx) => {
        const hecho = idx < pasoActual;
        const actual = idx === pasoActual;
        const estadoClase = hecho ? estilos.hecho : actual ? estilos.actual : estilos.pendiente;

        return (
          <li
            key={paso}
            aria-current={actual ? 'step' : undefined}
            className={`${estilos.paso} ${estadoClase}`}
          >
            <span className={`${estilos.marca} texto-etiqueta`} aria-hidden="true">
              {hecho ? '✓' : idx + 1}
            </span>
            <span className="texto-secundario-fuerte">{paso}</span>
          </li>
        );
      })}
    </ol>
  );
}
