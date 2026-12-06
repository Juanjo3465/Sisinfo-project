import { useEffect, useRef, useState } from 'react';
import { useClaveIdempotencia, useTrabajo } from '../../api/ayudas.js';
import {
  Aviso,
  Boton,
  Chip,
  GrupoChipsFiltro,
  ParesClaveValor,
  Seccion,
  Selector,
  Tabla,
  Vacio,
  useDialogos,
  useEstadoDeConsulta,
  useNotificaciones,
} from '../../components/ui/index.js';
import { formatearFechaHora } from '../../formato.js';
import {
  descargarArchivo,
  useAceptarSugerencias,
  useAplicarCarga,
  useCarga,
  useCorregirObservacion,
  useDescartarCarga,
  useObservacionesCarga,
} from './api.js';
import { PanelCorregirFila } from './PanelCorregirFila.jsx';
import {
  ESTADOS_CARGA,
  ESTADOS_OBSERVACION,
  TIPOS_CARGA,
  TIPOS_OBSERVACION,
  seAplica,
  seDescarta,
} from './tipos.js';
import estilos from './PanelRevisarCarga.module.css';

const TAMANO_PAGINA = 25;
const FILTROS_ESTADO = [
  { clave: 'por_corregir', texto: 'Pendientes' },
  { clave: 'corregida', texto: 'Corregidas' },
  { clave: 'aceptada', texto: 'Aceptadas' },
  { clave: '', texto: 'Todas' },
];
const OPCIONES_TIPO = Object.entries(TIPOS_OBSERVACION).map(([valor, etiqueta]) => ({
  valor,
  etiqueta,
}));

/**
 * Revisión de una carga: resumen, observaciones, corrección de filas y acciones.
 * - `cargaId`: la carga a revisar.
 * - `puedeOperar`: corregir, aceptar sugerencias y aplicar (falso para quien solo lee).
 * - `puedeDescartar`: muestra «Descartar carga» (Dinámica y censo, solo Nutrición).
 * - `slotPublicar`: botón «Publicar» que pone Programación para Dinámica y censo.
 * - `alDescartada`, `alAplicada`: la pantalla decide a dónde ir después.
 */
export function PanelRevisarCarga({
  cargaId,
  puedeOperar = true,
  puedeDescartar = false,
  slotPublicar = null,
  alDescartada,
  alAplicada,
}) {
  const { notificar, notificarDescarga } = useNotificaciones();
  const { confirmar } = useDialogos();
  const carga = useCarga(cargaId);
  const estadoCarga = carga.data?.estado;

  const [filtroEstado, setFiltroEstado] = useState('por_corregir');
  const [filtroTipo, setFiltroTipo] = useState('');
  const [pagina, setPagina] = useState(1);
  const [enCorreccion, setEnCorreccion] = useState(null);
  const [erroresServidor, setErroresServidor] = useState({});
  const [trabajoAplicarId, setTrabajoAplicarId] = useState(null);
  const avisadaAplicada = useRef(false);
  const avisadaFallida = useRef(null);
  const claveSugerencias = useClaveIdempotencia();
  const claveDescartar = useClaveIdempotencia();
  const claveAplicar = useClaveIdempotencia();

  const hayObservaciones =
    Boolean(estadoCarga) && !['validando', 'rechazada', 'descartada'].includes(estadoCarga);
  const observaciones = useObservacionesCarga(
    cargaId,
    { estado: filtroEstado, tipo: filtroTipo, pagina, tamano: TAMANO_PAGINA },
    { habilitado: hayObservaciones }
  );
  const trabajoAplicar = useTrabajo(trabajoAplicarId);

  const corregir = useCorregirObservacion(cargaId);
  const aceptarSugerencias = useAceptarSugerencias(cargaId);
  const descartar = useDescartarCarga(cargaId);
  const aplicar = useAplicarCarga(cargaId);

  useEffect(() => {
    if (estadoCarga === 'incluida' && trabajoAplicarId && !avisadaAplicada.current) {
      avisadaAplicada.current = true;
      notificar({ mensaje: 'Carga aplicada' });
      alAplicada?.(carga.data);
    }
  }, [estadoCarga, trabajoAplicarId, notificar, alAplicada, carga.data]);

  useEffect(() => {
    if (
      trabajoAplicar.data?.estado === 'fallido' &&
      trabajoAplicarId &&
      avisadaFallida.current !== trabajoAplicarId
    ) {
      avisadaFallida.current = trabajoAplicarId;
      notificar({
        mensaje: trabajoAplicar.data?.ultimo_error ?? 'No se pudo aplicar la carga',
        esError: true,
      });
    }
  }, [
    trabajoAplicar.data?.estado,
    trabajoAplicar.data?.ultimo_error,
    trabajoAplicarId,
    notificar,
  ]);

  const estado = useEstadoDeConsulta(carga, {
    tituloNoEncontrado: 'Carga no encontrada',
    detalleNoEncontrado: 'La carga no existe o no tienes acceso a ella.',
  });
  if (!estado.listo) return estado.elemento;

  const c = carga.data;
  const abierta = estadoCarga === 'por_corregir' || estadoCarga === 'lista';
  const puedeAceptarSugerencias = puedeOperar && estadoCarga === 'por_corregir';
  const puedeAplicar = puedeOperar && seAplica(c.tipo) && estadoCarga === 'lista';
  const puedeQuitar = puedeDescartar && seDescarta(c.tipo) && abierta;

  const avisarError = (error) => {
    notificar({ mensaje: error?.message ?? 'No se pudo completar la acción', esError: true });
  };

  const cambiarFiltroEstado = (valor) => {
    setFiltroEstado(valor);
    setPagina(1);
  };

  const guardarCorreccion = async (datos) => {
    setErroresServidor({});
    try {
      await corregir.mutateAsync({ observacionId: enCorreccion.id, ...datos });
      setEnCorreccion(null);
      notificar({
        mensaje: datos.accion === 'corregir' ? 'Corrección guardada' : 'Observación aceptada',
      });
    } catch (error) {
      if (error?.estado === 400) setErroresServidor(error.campos ?? {});
      if (error?.estado === 409) setEnCorreccion(null);
      avisarError(error);
    }
  };

  const aceptarTodas = async () => {
    const acepta = await confirmar({
      titulo: 'Aceptar sugerencias',
      mensaje:
        'Se aceptarán todas las sugerencias pendientes de esta carga. Las observaciones sin sugerencia seguirán abiertas.',
      textoConfirmar: 'Sí, aceptar sugerencias',
    });
    if (!acepta) return;
    try {
      const resultado = await aceptarSugerencias.mutateAsync({
        claveIdempotencia: claveSugerencias.clave,
      });
      claveSugerencias.renovar();
      notificar({
        mensaje:
          resultado.aceptadas > 0
            ? `${resultado.aceptadas} sugerencias aceptadas`
            : 'No había sugerencias pendientes',
      });
    } catch (error) {
      avisarError(error);
    }
  };

  const descartarCarga = async () => {
    const acepta = await confirmar({
      titulo: 'Descartar carga',
      mensaje:
        'La carga saldrá del borrador y quedará descartada. Esta acción no se puede deshacer.',
      textoConfirmar: 'Sí, descartar',
      tipoConfirmar: 'Alerta',
    });
    if (!acepta) return;
    try {
      await descartar.mutateAsync({ claveIdempotencia: claveDescartar.clave });
      claveDescartar.renovar();
      notificar({ mensaje: 'Carga descartada' });
      alDescartada?.();
    } catch (error) {
      avisarError(error);
    }
  };

  const aplicarCarga = async () => {
    const filasAplicables = (c.filas_validas ?? 0) + (c.filas_novedad ?? 0);
    const acepta = await confirmar({
      titulo: 'Aplicar carga',
      mensaje: `Las ${filasAplicables} filas aplicables de esta carga pasarán a los registros. Mientras se aplica no se puede cerrar el periodo.`,
      textoConfirmar: 'Sí, aplicar carga',
    });
    if (!acepta) return;
    try {
      const respuesta = await aplicar.mutateAsync({ claveIdempotencia: claveAplicar.clave });
      claveAplicar.renovar();
      avisadaAplicada.current = false;
      setTrabajoAplicarId(respuesta.trabajo.id);
    } catch (error) {
      avisarError(error);
    }
  };

  const bajar = async () => {
    try {
      await descargarArchivo(c.archivo.id, c.archivo.nombre);
      notificarDescarga();
    } catch (error) {
      avisarError(error);
    }
  };

  const lista = observaciones.data;
  const filas = (lista?.elementos ?? []).map((o) => ({
    id: o.id,
    numero: o.fila.numero_fila,
    campo: o.campo,
    valor_archivo: o.valor_archivo ?? '—',
    que_corregir: o.que_corregir,
    sugerencia: o.sugerencia ?? '—',
    estado: ESTADOS_OBSERVACION[o.estado] ?? o.estado,
    original: o,
  }));
  const puedeCorregirFila = (o) => puedeOperar && abierta && o.estado === 'por_corregir';

  const columnas = [
    { clave: 'numero', titulo: 'Fila' },
    { clave: 'campo', titulo: 'Campo' },
    { clave: 'valor_archivo', titulo: 'Valor del archivo' },
    { clave: 'que_corregir', titulo: 'Qué corregir' },
    { clave: 'sugerencia', titulo: 'Sugerencia' },
    { clave: 'estado', titulo: 'Estado' },
    {
      clave: 'acciones',
      titulo: 'Acciones',
      render: (fila) =>
        puedeCorregirFila(fila.original) ? (
          <Boton
            tipo="Secundario"
            texto="Corregir"
            aria-label={`Corregir fila ${fila.numero}, ${fila.campo}`}
            alHacerClic={() => {
              setErroresServidor({});
              setEnCorreccion(fila.original);
            }}
          />
        ) : null,
    },
  ];

  const resumen = [
    { clave: 'Tipo', valor: TIPOS_CARGA[c.tipo]?.etiqueta ?? c.tipo },
    { clave: 'Estado', valor: ESTADOS_CARGA[c.estado] ?? c.estado },
    { clave: 'Archivo', valor: c.archivo?.nombre ?? '—' },
    { clave: 'Cargada por', valor: c.cargada_por?.nombre ?? '—' },
    { clave: 'Cargada el', valor: formatearFechaHora(c.cargada_en) },
    { clave: 'Filas leídas', valor: c.filas_leidas },
    { clave: 'Filas válidas', valor: c.filas_validas },
    { clave: 'Filas con error', valor: c.filas_con_error },
    { clave: 'Filas de novedad', valor: c.filas_novedad },
  ];

  const aplicando = estadoCarga === 'aplicando';

  return (
    <div className={estilos.panel}>
      {estadoCarga === 'rechazada' ? (
        <Aviso
          tipo="Error"
          titulo="La carga fue rechazada"
          detalle={c.mensaje_rechazo ?? 'El archivo no se pudo leer.'}
        />
      ) : null}
      {c.tardia ? (
        <Aviso
          tipo="Atencion"
          titulo="Carga tardía"
          detalle="El periodo está en revisión: esta carga se incluirá como dato tardío."
        />
      ) : null}
      {estadoCarga === 'descartada' ? (
        <Aviso tipo="Info" titulo="Carga descartada" detalle="Ya no entra al borrador." />
      ) : null}
      {trabajoAplicar.data?.estado === 'fallido' ? (
        <Aviso
          tipo="Error"
          titulo="No se pudo aplicar la carga"
          detalle={
            trabajoAplicar.data?.ultimo_error
              ? `${trabajoAplicar.data.ultimo_error} La carga volvió a «Lista» y puedes reintentar.`
              : 'La carga volvió a «Lista» y puedes reintentar.'
          }
        />
      ) : null}

      <Seccion titulo="Resumen de la carga">
        <ParesClaveValor pares={resumen} />
        {c.archivo ? (
          <div className={estilos.acciones}>
            <Boton tipo="Secundario" texto="Descargar archivo" alHacerClic={bajar} />
          </div>
        ) : null}
      </Seccion>

      {aplicando ? (
        <p role="status" className={`${estilos.progreso} texto-secundario`}>
          {trabajoAplicar.data?.avance?.total
            ? `Aplicando la carga · ${trabajoAplicar.data.avance.hechas} de ${trabajoAplicar.data.avance.total} filas`
            : 'Aplicando la carga…'}
        </p>
      ) : null}

      {hayObservaciones ? (
        <Seccion titulo="Observaciones">
          <div className={estilos.filtros}>
            <GrupoChipsFiltro etiqueta="Estado de la observación">
              {FILTROS_ESTADO.map((f) => (
                <Chip
                  key={f.clave || 'todas'}
                  esRadio
                  texto={f.texto}
                  seleccionado={filtroEstado === f.clave}
                  alHacerClic={() => cambiarFiltroEstado(f.clave)}
                />
              ))}
            </GrupoChipsFiltro>
            <Selector
              etiqueta="Tipo de observación"
              valor={filtroTipo}
              opciones={OPCIONES_TIPO}
              placeholder="Elige una opción"
              alCambiar={(valor) => {
                setFiltroTipo(valor);
                setPagina(1);
              }}
            />
          </div>

          {observaciones.isError ? (
            <Aviso tipo="Error" titulo="No se pudieron cargar las observaciones" />
          ) : filas.length === 0 && !observaciones.isPending ? (
            <Vacio
              titulo={
                filtroEstado === 'por_corregir' ? 'Sin observaciones pendientes' : 'Sin resultados'
              }
              detalle="No hay observaciones con estos filtros."
            />
          ) : (
            <Tabla
              columnas={columnas}
              filas={filas}
              paginacion={{
                pagina,
                totalPaginas: Math.max(1, Math.ceil((lista?.total ?? 0) / TAMANO_PAGINA)),
                tamano: TAMANO_PAGINA,
              }}
              alCambiarPagina={setPagina}
              mapearAMovil={(fila) => ({
                titulo: `Fila ${fila.numero} · ${fila.campo}`,
                detalle: fila.que_corregir,
                valor: fila.estado,
                alHacerClic: puedeCorregirFila(fila.original)
                  ? () => {
                      setErroresServidor({});
                      setEnCorreccion(fila.original);
                    }
                  : undefined,
              })}
            />
          )}
        </Seccion>
      ) : null}

      <div className={estilos.acciones}>
        {puedeAceptarSugerencias ? (
          <Boton
            tipo="Secundario"
            texto="Aceptar sugerencias"
            deshabilitado={aceptarSugerencias.isPending}
            alHacerClic={aceptarTodas}
          />
        ) : null}
        {puedeAplicar ? (
          <Boton
            texto="Aplicar carga"
            deshabilitado={aplicar.isPending}
            alHacerClic={aplicarCarga}
          />
        ) : null}
        {puedeOperar && !seAplica(c.tipo) && estadoCarga === 'lista' ? slotPublicar : null}
        {puedeQuitar ? (
          <Boton
            tipo="Alerta"
            texto="Descartar carga"
            deshabilitado={descartar.isPending}
            alHacerClic={descartarCarga}
          />
        ) : null}
      </div>

      <PanelCorregirFila
        observacion={enCorreccion}
        alCerrar={() => setEnCorreccion(null)}
        alGuardar={guardarCorreccion}
        guardando={corregir.isPending}
        errores={erroresServidor}
      />
    </div>
  );
}
