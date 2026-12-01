import { formatearHora } from '../../../formato.js';
import { Aviso } from '../Aviso/Aviso.jsx';
import { Boton } from '../Boton/Boton.jsx';
import estilos from './EstadosComunes.module.css';

export function Cargando({ mensaje = 'Cargando información…' }) {
  return (
    <div role="status" aria-live="polite" className={estilos.bloque}>
      <p className="texto-cuerpo">{mensaje}</p>
    </div>
  );
}

export function Vacio({
  titulo = 'Sin registros',
  detalle = 'No hay elementos para mostrar.',
  accion,
}) {
  return (
    <div className={estilos.bloque}>
      <Aviso tipo="Info" titulo={titulo} detalle={detalle}>
        {accion ? (
          <div className={estilos.accion}>
            <Boton tipo="Secundario" texto={accion.texto} alHacerClic={accion.alHacerClic} />
          </div>
        ) : null}
      </Aviso>
    </div>
  );
}

export function ErrorDeCarga({
  titulo = 'No se pudo cargar la información',
  detalle = 'Revisa tu conexión e intenta nuevamente.',
  hora,
  alReintentar,
}) {
  const textoHora = hora ? ` (${formatearHora(hora)})` : '';
  return (
    <div className={estilos.bloque}>
      <Aviso tipo="Error" titulo={`${titulo}${textoHora}`} detalle={detalle}>
        {alReintentar ? (
          <div className={estilos.accion}>
            <Boton tipo="Secundario" texto="Reintentar" alHacerClic={alReintentar} />
          </div>
        ) : null}
      </Aviso>
    </div>
  );
}

export function AvisoSinPermiso({
  titulo = 'No tienes permiso para ver esta información',
  detalle = 'Solicita el acceso al líder de tu área o a Administración TI.',
}) {
  return (
    <div className={estilos.bloque}>
      <Aviso tipo="Atencion" titulo={titulo} detalle={detalle} />
    </div>
  );
}

export function PeriodoAprobado({
  detalle = 'Las modificaciones posteriores deben registrarse como ajuste.',
}) {
  return (
    <Aviso
      tipo="Atencion"
      titulo="Periodo aprobado: los cambios van como ajuste"
      detalle={detalle}
    />
  );
}

export function ActualizadoA({ fecha }) {
  if (!fecha) return null;
  return (
    <p className={`${estilos.actualizado} texto-leyenda`}>
      Actualizado a las {formatearHora(fecha)}
    </p>
  );
}

function esDatosVacios(datos) {
  if (Array.isArray(datos)) return datos.length === 0;
  if (datos && typeof datos === 'object') {
    if (Array.isArray(datos.elementos)) return datos.elementos.length === 0;
    if (Array.isArray(datos.items)) return datos.items.length === 0;
  }
  return false;
}

export function useEstadoDeConsulta(
  consulta,
  {
    estaVacio,
    mensajeCargando,
    tituloVacio,
    detalleVacio,
    accionVacio,
    tituloNoEncontrado = 'No encontrado',
    detalleNoEncontrado = 'El registro solicitado no existe o ya no está disponible.',
  } = {}
) {
  if (consulta.isPending) {
    return { listo: false, elemento: <Cargando mensaje={mensajeCargando} /> };
  }
  if (consulta.isError) {
    if (consulta.error?.estado === 403) {
      return { listo: false, elemento: <AvisoSinPermiso /> };
    }
    if (consulta.error?.estado === 404) {
      return {
        listo: false,
        elemento: <Vacio titulo={tituloNoEncontrado} detalle={detalleNoEncontrado} />,
      };
    }
    return {
      listo: false,
      elemento: (
        <ErrorDeCarga
          hora={consulta.errorUpdatedAt ? new Date(consulta.errorUpdatedAt) : undefined}
          alReintentar={() => consulta.refetch?.()}
        />
      ),
    };
  }
  const vacio = estaVacio ? estaVacio(consulta.data) : esDatosVacios(consulta.data);
  if (vacio) {
    return {
      listo: false,
      elemento: <Vacio titulo={tituloVacio} detalle={detalleVacio} accion={accionVacio} />,
    };
  }
  return { listo: true, elemento: null };
}
