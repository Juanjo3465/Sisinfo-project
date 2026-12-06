import { useId } from 'react';
import estilos from './FormularioCarga.module.css';

// Lista de opciones nativa con la misma etiqueta y error que `CampoTexto`.
// Es de uso interno del módulo `cargas`.
export function Selector({
  etiqueta,
  valor,
  opciones,
  alCambiar,
  mensajeError,
  deshabilitado = false,
}) {
  const id = useId();
  const idError = `${id}-error`;
  return (
    <div className={estilos.selector}>
      <label htmlFor={id} className="texto-etiqueta">
        {etiqueta}
      </label>
      <select
        id={id}
        value={valor}
        disabled={deshabilitado}
        aria-invalid={mensajeError ? 'true' : undefined}
        aria-describedby={mensajeError ? idError : undefined}
        onChange={(e) => alCambiar(e.target.value)}
        className={`${estilos.control} ${mensajeError ? estilos.conError : ''} texto-cuerpo`.trim()}
      >
        <option value="">Elige una opción</option>
        {opciones.map((o) => (
          <option key={o.valor} value={o.valor}>
            {o.etiqueta}
          </option>
        ))}
      </select>
      {mensajeError ? (
        <p id={idError} className={`${estilos.error} texto-secundario`}>
          {mensajeError}
        </p>
      ) : null}
    </div>
  );
}
