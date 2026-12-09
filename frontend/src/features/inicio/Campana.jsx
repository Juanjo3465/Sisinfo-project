import { useState } from 'react';
import { formatearFechaHora } from '../../formato.js';
import { FilaLista } from '../../components/ui/FilaLista/FilaLista.jsx';
import { PanelDeslizante } from '../../components/ui/PanelDeslizante/PanelDeslizante.jsx';
import { Vacio } from '../../components/ui/EstadosComunes/EstadosComunes.jsx';
import { useAvisos } from './useAvisos.js';
import estilos from './Campana.module.css';

export function Campana({ rolBase = 'nutricion', usuarioId = null }) {
  const [abierto, setAbierto] = useState(false);
  const habilitado = rolBase !== 'admin_ti';
  const {
    elementos,
    cantidadNuevos,
    incompleto,
    hayMas,
    cargandoMas,
    cargarMas,
    marcarTodosVistos,
  } = useAvisos({
    habilitado,
    usuarioId,
  });

  if (!habilitado) return null;

  const abrir = () => {
    setAbierto(true);
    marcarTodosVistos();
  };

  return (
    <>
      <button
        type="button"
        onClick={abrir}
        aria-label={cantidadNuevos > 0 ? `Avisos (${cantidadNuevos} nuevos)` : 'Avisos'}
        className={`${estilos.boton} texto-secundario`}
      >
        <span>Avisos</span>
        {cantidadNuevos > 0 ? (
          <span className={`${estilos.insignia} texto-leyenda-fuerte`}>{cantidadNuevos}</span>
        ) : null}
      </button>

      <PanelDeslizante abierto={abierto} titulo="Avisos" alCerrar={() => setAbierto(false)}>
        {incompleto ? (
          <p role="status" className={`${estilos.incompleto} texto-etiqueta`}>
            Algunos avisos no se pudieron cargar. La lista puede estar incompleta.
          </p>
        ) : null}
        {elementos.length === 0 ? (
          <Vacio titulo="Sin avisos nuevos" detalle="No hay novedades recientes." />
        ) : (
          <div className={estilos.lista}>
            {elementos.map((av) => (
              <FilaLista
                key={av.id}
                titulo={av.texto}
                detalle={formatearFechaHora(av.en)}
                a={av.ruta}
                alHacerClic={() => setAbierto(false)}
              />
            ))}
          </div>
        )}
        {hayMas ? (
          <button
            type="button"
            onClick={cargarMas}
            disabled={cargandoMas}
            className={`${estilos.verMas} texto-etiqueta`}
          >
            {cargandoMas ? 'Cargando…' : 'Ver más'}
          </button>
        ) : null}
      </PanelDeslizante>
    </>
  );
}
