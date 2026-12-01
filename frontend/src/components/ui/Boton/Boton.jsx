import estilos from './Boton.module.css';

export function Boton({
  texto,
  children,
  tipo = 'Primario',
  tamano = 'Normal',
  deshabilitado = false,
  notaDeshabilitado,
  type = 'button',
  alHacerClic,
  onClick,
  className = '',
  ...props
}) {
  const claseTipo =
    tipo === 'Secundario'
      ? estilos.secundario
      : tipo === 'Alerta'
        ? estilos.alerta
        : estilos.primario;
  const claseTamano = tamano === 'Grande' ? estilos.grande : estilos.normal;

  return (
    <span className={estilos.contenedor}>
      <button
        type={type}
        disabled={deshabilitado}
        onClick={alHacerClic ?? onClick}
        className={`${estilos.boton} ${claseTipo} ${claseTamano} ${className}`.trim()}
        {...props}
      >
        {texto ?? children}
      </button>
      {deshabilitado && notaDeshabilitado ? (
        <span className={`${estilos.nota} texto-leyenda`}>{notaDeshabilitado}</span>
      ) : null}
    </span>
  );
}
