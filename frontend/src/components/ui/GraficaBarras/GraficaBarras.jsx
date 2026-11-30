import estilos from './GraficaBarras.module.css';

export function GraficaBarras({ elementos = [], maximo: maximoExplicito, className = '' }) {
  const maximo =
    maximoExplicito ?? Math.max(1, ...elementos.map((el) => Number(el.valor) || 0));

  return (
    <ul className={`${estilos.lista} ${className}`.trim()}>
      {elementos.map((el) => (
        <li key={el.etiqueta} className={estilos.fila}>
          <span className={`${estilos.etiqueta} texto-secundario`}>{el.etiqueta}</span>
          <progress
            value={el.valor}
            max={maximo}
            aria-label={`${el.etiqueta}: ${el.valorTexto ?? el.valor}`}
            className={`${estilos.barra} ${el.problema ? estilos.problema : ''}`}
          />
          <span className={`${estilos.valor} texto-dato-fuerte`}>{el.valorTexto ?? el.valor}</span>
        </li>
      ))}
    </ul>
  );
}
