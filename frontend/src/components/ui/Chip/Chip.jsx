import estilos from './Chip.module.css';

const CLASE_POR_TIPO = {
  EnLinea: estilos.enLinea,
  Contingencia: estilos.contingencia,
  Plantilla: estilos.plantilla,
  FiltroActivo: estilos.filtroActivo,
  Filtro: estilos.filtro,
  Cambio: estilos.cambio,
};

export function Chip({
  texto,
  tipo = 'Filtro',
  alHacerClic,
  esRadio = false,
  seleccionado,
  className = '',
  ...props
}) {
  const interactivo = Boolean(alHacerClic) || esRadio;
  const activo = tipo === 'FiltroActivo' || Boolean(seleccionado);
  const claseTipo = CLASE_POR_TIPO[tipo] ?? estilos.filtro;

  if (interactivo) {
    return (
      <button
        type="button"
        role={esRadio ? 'radio' : undefined}
        aria-checked={esRadio ? activo : undefined}
        onClick={alHacerClic}
        className={`${estilos.chip} ${estilos.interactivo} ${claseTipo} texto-etiqueta ${className}`.trim()}
        {...props}
      >
        {texto}
      </button>
    );
  }

  return (
    <span className={`${estilos.chip} ${claseTipo} texto-etiqueta ${className}`.trim()} {...props}>
      {texto}
    </span>
  );
}

export function GrupoChipsFiltro({ etiqueta, children, className = '' }) {
  return (
    <div role="radiogroup" aria-label={etiqueta} className={`${estilos.grupo} ${className}`.trim()}>
      {children}
    </div>
  );
}
