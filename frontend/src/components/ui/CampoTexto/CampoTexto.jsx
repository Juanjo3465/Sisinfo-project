import { useId } from 'react';
import { Icono } from '../Icono/Icono.jsx';
import estilos from './CampoTexto.module.css';

export function CampoTexto({
  etiqueta,
  valor = '',
  alCambiar,
  placeholder,
  ayuda,
  mostrarAyuda = true,
  mensajeError,
  fecha = false,
  tipo = 'text',
  opcional = false,
  deshabilitado = false,
  nombre,
  id: idExterno,
  className = '',
  ...props
}) {
  const idGenerado = useId();
  const id = idExterno ?? idGenerado;
  const idAyuda = `${id}-ayuda`;
  const idError = `${id}-error`;

  const tieneError = Boolean(mensajeError);
  const tieneAyuda = Boolean(ayuda) && mostrarAyuda;
  const descritos = [tieneAyuda ? idAyuda : null, tieneError ? idError : null]
    .filter(Boolean)
    .join(' ');

  return (
    <div className={`${estilos.campo} ${className}`.trim()}>
      {etiqueta ? (
        <label htmlFor={id} className={`${estilos.etiqueta} texto-etiqueta`}>
          {etiqueta}
          {opcional ? <span className={estilos.opcional}> (opcional)</span> : null}
        </label>
      ) : null}

      <input
        id={id}
        name={nombre}
        type={fecha ? 'date' : tipo}
        value={valor}
        onChange={(e) => alCambiar?.(e.target.value, e)}
        placeholder={placeholder}
        disabled={deshabilitado}
        aria-invalid={tieneError ? 'true' : undefined}
        aria-describedby={descritos || undefined}
        className={`${estilos.entrada} ${tieneError ? estilos.entradaError : ''} texto-cuerpo`.trim()}
        {...props}
      />

      {tieneError ? (
        <p id={idError} role="alert" className={`${estilos.error} texto-leyenda-fuerte`}>
          <Icono tipo="Error" tamano={16} />
          <span>{mensajeError}</span>
        </p>
      ) : null}

      {tieneAyuda ? (
        <p id={idAyuda} className={`${estilos.ayuda} texto-leyenda`}>
          {ayuda}
        </p>
      ) : null}
    </div>
  );
}
