import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { erroresDeCampo, useClaveIdempotencia } from '../../api/ayudas.js';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  DialogoConfirmacion,
  EstadoComida,
  ParesClaveValor,
  Seccion,
  Selector,
  useEstadoDeConsulta,
  useNotificaciones,
} from '../../components/ui/index.js';
import { formatearFechaCorta, formatearFechaHora, formatearHora } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import { useFranjas } from '../parametros/index.js';
import {
  etiquetaEstado,
  useCancelarPeticion,
  useEditarPeticion,
  useMarcarPeticionVista,
  usePeticion,
} from './api.js';
import { horaBogota, instanteBogota } from './entrega.js';
import estilos from './Peticiones.module.css';

// Estado de la petición → indicador visual del sistema de diseño.
const ESTADO_VISUAL = {
  registrada: 'Programada',
  enviada: 'Enviada',
  cancelada: 'Novedad',
  no_elaborada: 'Novedad',
  no_entregada: 'Novedad',
};

const TEXTO_HITO = {
  registrada: 'Registrada',
  modificada: 'Modificada',
  vista_por_cocina: 'Vista en cocina',
  enviada: 'Enviada',
  cancelada: 'Cancelada',
  no_elaborada: 'No elaborada',
  no_entregada: 'No entregada',
};

const MOTIVO_CANCELACION = {
  usuario: 'La canceló quien la pidió',
  cambio_de_dieta: 'La reemplazó un cambio de dieta',
  novedad: 'Se canceló al resolver una novedad',
};

const TEXTO_ENTREGA = { ahora: 'Ahora', franja: 'En la franja', hora: 'A una hora' };

// 409 que puede responder una edición o una cancelación (guía P4 T8).
const TITULO_CONFLICTO = {
  edicion_vencida: 'Ya pasó la hora límite',
  ya_enviado: 'La petición ya salió de cocina',
  operacion_no_permitida: 'La petición ya está cerrada',
  cambio_concurrente: 'La petición cambió',
};

function detalleHito(h) {
  if (h.hito === 'cancelada') return MOTIVO_CANCELACION[h.detalle] ?? h.detalle;
  return h.detalle;
}

function Seguimiento({ hitos }) {
  return (
    <ol className={estilos.seguimiento} aria-label="Seguimiento de la petición">
      {hitos.map((h, indice) => (
        <li key={`${h.hito}-${indice}`} className={estilos.hito}>
          <span className="texto-cuerpo-fuerte">{TEXTO_HITO[h.hito] ?? h.hito}</span>
          <span className="texto-etiqueta">
            {[
              h.en ? formatearFechaHora(h.en) : null,
              h.por?.nombre ? `por ${h.por.nombre}` : null,
              detalleHito(h),
            ]
              .filter(Boolean)
              .join(' · ')}
          </span>
        </li>
      ))}
    </ol>
  );
}

/** Edición en línea: cantidad (adicionales) y entrega en otra franja o a otra hora. */
function FormularioEdicion({ peticion, alTerminar, alCerrar }) {
  const editar = useEditarPeticion();
  const franjas = useFranjas(peticion.fecha);
  const [cantidad, setCantidad] = useState(String(peticion.cantidad));
  const [entregaTipo, setEntregaTipo] = useState(peticion.entrega_tipo);
  const [franjaId, setFranjaId] = useState(String(peticion.franja.id));
  const [hora, setHora] = useState(
    peticion.entrega_tipo === 'hora' ? horaBogota(new Date(peticion.hora_entrega)) : ''
  );
  const [errores, setErrores] = useState({});
  const [resumen, setResumen] = useState(null);
  const refCantidad = useRef(null);
  const refFranja = useRef(null);
  const refHora = useRef(null);

  // M-8: la hora para filtrar franjas viene del servidor (`ahora_servidor`), no del reloj del
  // navegador; si faltara (caché vieja), `horaBogota` recae en la hora local como respaldo.
  const ahora = horaBogota(peticion.ahora_servidor ? new Date(peticion.ahora_servidor) : undefined);
  const opcionesFranja = (franjas.data?.elementos ?? [])
    .filter((f) => (peticion.es_dieta ? f.tipo === 'normal' : ahora < f.desde))
    .map((f) => ({ valor: String(f.id), etiqueta: `${f.nombre} (${f.desde}–${f.hasta})` }));

  const guardar = async (evento) => {
    evento.preventDefault();
    const cambios = {};
    if (!peticion.es_dieta && Number(cantidad) !== peticion.cantidad)
      cambios.cantidad = Number(cantidad);
    if (entregaTipo === 'franja' && String(peticion.franja.id) !== franjaId)
      Object.assign(cambios, { entrega_tipo: 'franja', franja_id: Number(franjaId) });
    if (entregaTipo === 'hora' && hora)
      Object.assign(cambios, {
        entrega_tipo: 'hora',
        hora_entrega: instanteBogota(peticion.fecha, hora),
      });
    if (!Object.keys(cambios).length) {
      alCerrar();
      return;
    }
    try {
      await editar.mutateAsync({ id: peticion.id, version: peticion.version, cambios });
      alTerminar({ ok: true });
    } catch (err) {
      if (err?.estado === 400) {
        const { campos, resumen: texto } = erroresDeCampo(err, {
          cantidad: refCantidad,
          franja_id: refFranja,
          hora_entrega: refHora,
        });
        setErrores(campos);
        setResumen(texto);
        return;
      }
      alTerminar({ ok: false, error: err });
    }
  };

  return (
    <Seccion titulo="Editar petición">
      <form onSubmit={guardar} noValidate className={estilos.formulario}>
        {resumen ? <Aviso tipo="Error" titulo={resumen} /> : null}
        <CampoTexto
          etiqueta="Cantidad"
          tipo="number"
          valor={cantidad}
          alCambiar={setCantidad}
          deshabilitado={peticion.es_dieta}
          ayuda={peticion.es_dieta ? 'Una dieta se pide de a una.' : undefined}
          mensajeError={errores.cantidad}
          nombre="cantidad"
          min="1"
          ref={refCantidad}
        />
        <Selector
          etiqueta="Entrega"
          valor={entregaTipo}
          alCambiar={setEntregaTipo}
          opciones={[
            { valor: 'franja', etiqueta: 'En una franja' },
            ...(peticion.es_dieta ? [] : [{ valor: 'hora', etiqueta: 'A una hora' }]),
          ]}
          nombre="entrega_tipo"
        />
        {entregaTipo === 'franja' ? (
          <Selector
            etiqueta="Franja"
            valor={franjaId}
            alCambiar={setFranjaId}
            opciones={opcionesFranja}
            mensajeError={errores.franja_id}
            nombre="franja_id"
            ref={refFranja}
          />
        ) : (
          <CampoTexto
            etiqueta="Hora de entrega"
            tipo="time"
            valor={hora}
            alCambiar={setHora}
            mensajeError={errores.hora_entrega}
            nombre="hora_entrega"
            ref={refHora}
          />
        )}
        <div className={estilos.acciones}>
          <Boton tipo="Secundario" texto="Descartar" alHacerClic={alCerrar} />
          <Boton tipo="Primario" texto="Guardar cambios" type="submit" />
        </div>
      </form>
    </Seccion>
  );
}

/**
 * Contratista: marca la petición como vista una sola vez al abrir el detalle. `useRef`
 * evita el doble POST del doble montaje de React StrictMode y de los re-render.
 */
function useMarcarVistaUnaVez(peticion, habilitado) {
  const marcar = useMarcarPeticionVista();
  const marcadas = useRef(new Set());
  const id = peticion?.id;
  const pendiente = habilitado && Boolean(peticion) && peticion.vista_por_cocina_en === null;
  useEffect(() => {
    if (!pendiente || marcadas.current.has(id)) return;
    marcadas.current.add(id);
    marcar.mutate({ id, claveIdempotencia: crypto.randomUUID() });
  }, [pendiente, id, marcar]);
}

function Contenido({ consulta, puedeEditar, puedeCancelar, alEditar, alCancelar }) {
  const estado = useEstadoDeConsulta(consulta, {
    tituloNoEncontrado: 'Petición no encontrada',
    detalleNoEncontrado: 'La petición no existe o ya no está disponible.',
  });
  if (!estado.listo) return estado.elemento;
  const p = consulta.data;
  // M-4/F-4: el servidor decide editable/cancelable (estado, es_dieta/S-44 y ventana); la UI
  // no lo recalcula con el reloj del navegador. Una dieta llega con puede_cancelar=false.
  const editable = Boolean(p.puede_editar);
  const cancelable = Boolean(p.puede_cancelar);
  const ubicacion = [p.seccion?.codigo, p.seccion?.nombre].filter(Boolean).join(' · ');

  return (
    <>
      <div className={estilos.estadoDetalle}>
        <EstadoComida estado={ESTADO_VISUAL[p.estado]} tamano="L" />
        <span className="texto-cuerpo-fuerte">{etiquetaEstado(p.estado)}</span>
      </div>
      <Seccion titulo="Paciente">
        <ParesClaveValor
          pares={[
            { clave: 'Nombre', valor: p.paciente.nombre ?? `Paciente #${p.paciente.id}` },
            { clave: 'Historia clínica', valor: p.paciente.historia_clinica ?? '—' },
            { clave: 'Servicio', valor: p.servicio?.nombre ?? '—' },
            { clave: 'Sección', valor: ubicacion || '—' },
            { clave: 'Cama', valor: p.cama?.codigo ?? '—' },
          ]}
        />
      </Seccion>
      <Seccion titulo="Petición">
        <ParesClaveValor
          pares={[
            { clave: 'Producto', valor: p.producto.nombre },
            { clave: 'Tipo', valor: p.es_dieta ? 'Cambio de dieta' : 'Adicional' },
            { clave: 'Cantidad', valor: p.cantidad },
            { clave: 'Fecha', valor: formatearFechaCorta(p.fecha) },
            { clave: 'Franja', valor: p.franja?.nombre ?? '—' },
            {
              clave: 'Entrega',
              valor: `${TEXTO_ENTREGA[p.entrega_tipo] ?? p.entrega_tipo} · ${formatearHora(p.hora_entrega)}`,
            },
            {
              clave: 'Editable hasta',
              valor: p.editable_hasta ? formatearHora(p.editable_hasta) : 'No aplica',
            },
            {
              clave: 'Prioridad',
              valor: p.prioridad
                ? (p.prioridad.criterio ?? `Orden ${p.prioridad.orden}`)
                : 'Sin prioridad',
            },
            ...(p.justificacion ? [{ clave: 'Justificación', valor: p.justificacion }] : []),
            ...(p.justificacion_marca
              ? [{ clave: 'Justificación de la marca', valor: p.justificacion_marca }]
              : []),
          ]}
        />
      </Seccion>
      <Seccion titulo="Seguimiento">
        <Seguimiento hitos={p.seguimiento ?? []} />
      </Seccion>
      {(puedeEditar && editable) || (puedeCancelar && cancelable) ? (
        <div className={estilos.acciones}>
          {puedeEditar && editable ? (
            <Boton tipo="Secundario" texto="Editar" alHacerClic={alEditar} />
          ) : null}
          {puedeCancelar && cancelable ? (
            <Boton tipo="Alerta" texto="Cancelar petición" alHacerClic={alCancelar} />
          ) : null}
        </div>
      ) : null}
    </>
  );
}

export function DetallePeticionExtra({ peticionId }) {
  const { puede } = useSesion();
  const { notificar } = useNotificaciones();
  const consulta = usePeticion(peticionId);
  const cancelar = useCancelarPeticion();
  const clave = useClaveIdempotencia();
  const [editando, setEditando] = useState(false);
  const [dialogo, setDialogo] = useState(false);
  const [conflicto, setConflicto] = useState(null);

  // Solo la cocina (envios.confirmar, D3) marca la vista; Enfermería y Hotelería no.
  useMarcarVistaUnaVez(consulta.data, puede('envios.confirmar'));

  const mostrarError = (error) => {
    setConflicto({
      titulo: TITULO_CONFLICTO[error?.codigo] ?? 'No se pudo completar la acción',
      detalle: error?.message,
    });
    if (error?.estado === 409) consulta.refetch();
  };

  const confirmarCancelacion = async () => {
    setDialogo(false);
    setConflicto(null);
    try {
      await cancelar.mutateAsync({ id: Number(peticionId), claveIdempotencia: clave.clave });
      notificar({ mensaje: 'Petición cancelada' });
    } catch (error) {
      mostrarError(error);
    } finally {
      clave.renovar();
    }
  };

  const terminarEdicion = ({ ok, error }) => {
    setEditando(false);
    if (ok) notificar({ mensaje: 'Petición modificada' });
    else mostrarError(error);
  };

  return (
    <>
      {conflicto ? (
        <Aviso tipo="Error" titulo={conflicto.titulo} detalle={conflicto.detalle} />
      ) : null}
      <Contenido
        consulta={consulta}
        puedeEditar={puede('peticiones.registrar') && !editando}
        puedeCancelar={puede('peticiones.cancelar')}
        alEditar={() => {
          setConflicto(null);
          setEditando(true);
        }}
        alCancelar={() => setDialogo(true)}
      />
      {editando && consulta.data ? (
        <FormularioEdicion
          peticion={consulta.data}
          alTerminar={terminarEdicion}
          alCerrar={() => setEditando(false)}
        />
      ) : null}
      {dialogo ? (
        <DialogoConfirmacion
          abierto
          titulo="¿Cancelar la petición?"
          mensaje="La petición queda cancelada y se conserva en el historial con quién y cuándo la canceló."
          textoConfirmar="Sí, cancelar"
          textoCancelar="Cancelar"
          tipoConfirmar="Alerta"
          alConfirmar={confirmarCancelacion}
          alCancelar={() => setDialogo(false)}
        />
      ) : null}
    </>
  );
}

/**
 * Detalle de la petición extra — ficha `docs/prototipo/p4/detalle-peticion-extra.md`.
 * Enfermería y Nutrición editan y cancelan; Contratista solo lee y marca la vista;
 * Hotelería solo lee. Cabecera: horario Oculto · regreso «Volver».
 */
export function DetallePeticionExtraPage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;
  const { id } = useParams();
  const navegar = useNavigate();
  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual}
      horario="Oculto"
      titulo="Detalle de la petición"
      alVolver={() => navegar(-1)}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <DetallePeticionExtra peticionId={id} />
    </Pantalla>
  );
}
