import { useId, useRef, useState } from 'react';
import { Boton } from '../Boton/Boton.jsx';
import { Icono } from '../Icono/Icono.jsx';
import estilos from './ZonaCarga.module.css';

export function ZonaCarga({
  instruccion = 'Arrastra el archivo aquí o selecciónalo desde tu equipo',
  formatos = '.xlsx, .xls',
  archivo,
  detalle,
  mensaje,
  mensajeError,
  deshabilitado = false,
  alElegirArchivo,
  className = '',
}) {
  const idInput = useId();
  const refInput = useRef(null);
  const [arrastrando, setArrastrando] = useState(false);

  const manejarArchivo = (lista) => {
    const elegido = lista?.[0];
    if (elegido && !deshabilitado) {
      alElegirArchivo?.(elegido);
    }
  };

  const claseEstado = mensajeError
    ? estilos.error
    : archivo
      ? estilos.conArchivo
      : arrastrando
        ? estilos.arrastrando
        : estilos.vacia;

  return (
    <div
      onDragOver={(e) => {
        e.preventDefault();
        if (!deshabilitado) setArrastrando(true);
      }}
      onDragLeave={() => setArrastrando(false)}
      onDrop={(e) => {
        e.preventDefault();
        setArrastrando(false);
        manejarArchivo(e.dataTransfer?.files);
      }}
      className={`${estilos.zona} ${claseEstado} ${className}`.trim()}
    >
      <input
        ref={refInput}
        id={idInput}
        type="file"
        accept={formatos}
        aria-label={instruccion}
        disabled={deshabilitado}
        onChange={(e) => {
          manejarArchivo(e.target.files);
          e.target.value = '';
        }}
        className={estilos.oculto}
      />

      {archivo ? (
        <div className={estilos.resumen}>
          <Icono tipo={mensajeError ? 'Error' : 'Exito'} tamano={24} />
          <div className={estilos.textos}>
            <span className="texto-cuerpo-fuerte">{archivo.name ?? archivo}</span>
            {detalle ? (
              <span className={`${estilos.detalle} texto-secundario`}>{detalle}</span>
            ) : null}
          </div>
        </div>
      ) : (
        <div className={estilos.textos}>
          <p className={`${estilos.instruccion} texto-cuerpo-fuerte`}>{instruccion}</p>
          <p className={`${estilos.formatos} texto-leyenda`}>Formatos permitidos: {formatos}</p>
        </div>
      )}

      {mensaje && !mensajeError ? (
        <p className={`${estilos.mensaje} texto-secundario`}>{mensaje}</p>
      ) : null}

      {mensajeError ? (
        <p role="alert" className={`${estilos.errorTexto} texto-secundario-fuerte`}>
          <Icono tipo="Error" tamano={18} />
          <span>{mensajeError}</span>
        </p>
      ) : null}

      <div>
        <Boton
          tipo="Secundario"
          texto={archivo ? 'Cambiar archivo' : 'Elegir archivo'}
          deshabilitado={deshabilitado}
          alHacerClic={() => refInput.current?.click()}
        />
      </div>
    </div>
  );
}
