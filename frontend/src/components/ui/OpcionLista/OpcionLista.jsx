import estilos from './OpcionLista.module.css';

export function OpcionLista({
  titulo,
  descripcion,
  mostrarDescripcion = true,
  seleccionada = false,
  alHacerClic,
  className = '',
}) {
  return (
    <button
      type="button"
      role="option"
      aria-selected={seleccionada}
      onClick={alHacerClic}
      className={`${estilos.opcion} ${seleccionada ? estilos.seleccionada : ''} ${className}`.trim()}
    >
      <span className={`${estilos.titulo} texto-cuerpo-fuerte`}>{titulo}</span>
      {mostrarDescripcion && descripcion ? (
        <span className={`${estilos.descripcion} texto-secundario`}>{descripcion}</span>
      ) : null}
    </button>
  );
}
