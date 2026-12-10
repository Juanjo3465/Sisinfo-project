import { useEffect, useRef, useState } from 'react';
import { useClaveIdempotencia, useTrabajo } from '../../api/ayudas.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  RielPasos,
  Selector,
  ZonaCarga,
  useNotificaciones,
} from '../../components/ui/index.js';
import { useCarga, useSubirCarga } from './api.js';
import {
  FORMATOS_PERMITIDOS,
  MODOS_CONVENIOS,
  SUBTIPOS_CONTINGENCIA,
  TIPOS_CARGA,
  cargaIdDeRecurso,
  validarArchivo,
  validarCampos,
} from './tipos.js';
import estilos from './FormularioCarga.module.css';

const PASOS = ['Elegir archivo', 'Revisar archivo'];
const FORMATOS_TEXTO = FORMATOS_PERMITIDOS.map((f) => `.${f}`).join(', ');
const VALORES_INICIALES = {
  fecha_servicio: '',
  franja_id: '',
  mes: '',
  modo: 'novedades',
  subtipo: '',
  motivo: '',
};

/**
 * Formulario de subida de una carga, común a todos los roles que cargan archivos.
 * - `tipo`: uno de `TIPOS_CARGA`; define los campos que se piden.
 * - `franjas`: `[{ id, nombre }]` para los tipos que piden franja.
 * - `subtipos`: opciones de contingencia que puede subir quien usa la pantalla.
 * - `alTerminar(carga)`: la carga quedó `por_corregir` o `lista`; la pantalla lleva a revisarla.
 * - `alCancelar`: botón Cancelar (se oculta si no se pasa).
 */
export function FormularioCarga(props) {
  return <FormularioCargaInterno key={props.tipo} {...props} />;
}

function FormularioCargaInterno({
  tipo,
  franjas = [],
  subtipos = SUBTIPOS_CONTINGENCIA,
  deducirMes = null,
  alCambiarCampo,
  alTerminar,
  alCancelar,
}) {
  const config = TIPOS_CARGA[tipo];
  const { notificar } = useNotificaciones();
  const { clave, renovar } = useClaveIdempotencia();
  const subir = useSubirCarga();

  const [archivo, setArchivo] = useState(null);
  const [errorArchivo, setErrorArchivo] = useState(null);
  const [valores, setValores] = useState(VALORES_INICIALES);
  const [erroresCampos, setErroresCampos] = useState({});
  const [errorGeneral, setErrorGeneral] = useState(null);
  const [trabajoId, setTrabajoId] = useState(null);
  const [cargaId, setCargaId] = useState(null);
  const avisada = useRef(false);

  const trabajo = useTrabajo(trabajoId);
  const estadoTrabajo = trabajo.data?.estado;
  const terminado = estadoTrabajo === 'terminado';
  const carga = useCarga(cargaId, { habilitado: terminado });
  const resultado = carga.data;

  useEffect(() => {
    if (!resultado || avisada.current) return;
    if (resultado.estado === 'por_corregir' || resultado.estado === 'lista') {
      avisada.current = true;
      notificar({ mensaje: 'Archivo validado · revisa el resultado' });
      alTerminar?.(resultado);
    }
  }, [resultado, notificar, alTerminar]);

  if (!config) {
    return <Aviso tipo="Error" titulo="Tipo de carga desconocido" />;
  }

  const enviando = subir.isPending;
  const validando = Boolean(trabajoId) && !resultado && estadoTrabajo !== 'fallido';
  const ocupado = enviando || validando;
  const rechazada = resultado?.estado === 'rechazada';
  const fallido = estadoTrabajo === 'fallido';
  const listoParaRevisar = resultado && !rechazada;

  const cambiar = (campo) => (valor) => {
    setValores((previo) => ({ ...previo, [campo]: valor }));
    setErroresCampos((previo) => ({ ...previo, [campo]: undefined }));
    alCambiarCampo?.(campo, valor);
  };

  const reiniciar = () => {
    setArchivo(null);
    setErrorArchivo(null);
    setErrorGeneral(null);
    setTrabajoId(null);
    setCargaId(null);
    avisada.current = false;
  };

  const elegirArchivo = (elegido) => {
    setArchivo(elegido);
    setErrorArchivo(validarArchivo(elegido));
    setErrorGeneral(null);
    if (elegido && deducirMes && config.campos.includes('mes')) {
      const sugerido = deducirMes(elegido.name);
      if (sugerido) {
        setValores((previo) => (previo.mes ? previo : { ...previo, mes: sugerido }));
        setErroresCampos((previo) => ({ ...previo, mes: undefined }));
      }
    }
  };

  const enviar = async (evento) => {
    evento.preventDefault();
    const errorDeArchivo = validarArchivo(archivo);
    const errores = validarCampos(tipo, valores);
    setErrorArchivo(errorDeArchivo);
    setErroresCampos(errores);
    if (errorDeArchivo || Object.keys(errores).length > 0) return;

    setErrorGeneral(null);
    const campos = Object.fromEntries(config.campos.map((c) => [c, valores[c]]));
    try {
      const respuesta = await subir.mutateAsync({
        tipo,
        archivo,
        campos,
        claveIdempotencia: clave,
      });
      renovar();
      avisada.current = false;
      setCargaId(cargaIdDeRecurso(respuesta.recurso));
      setTrabajoId(respuesta.trabajo.id);
    } catch (error) {
      if (error?.estado === 400 && Object.keys(error.campos ?? {}).length > 0) {
        const { archivo: delArchivo, ...delFormulario } = error.campos;
        if (delArchivo) setErrorArchivo(delArchivo);
        setErroresCampos(delFormulario);
      }
      setErrorGeneral(error?.message ?? 'No se pudo subir el archivo');
    }
  };

  const error = (campo) => erroresCampos[campo];
  const pide = (campo) => config.campos.includes(campo);

  return (
    <form className={estilos.formulario} onSubmit={enviar} noValidate>
      <RielPasos pasos={PASOS} pasoActual={listoParaRevisar ? 1 : 0} />

      {pide('subtipo') ? (
        <Selector
          etiqueta="Tipo de contingencia"
          valor={valores.subtipo}
          opciones={subtipos}
          placeholder="Elige una opción"
          alCambiar={cambiar('subtipo')}
          mensajeError={error('subtipo')}
          deshabilitado={ocupado}
        />
      ) : null}

      {config.campos.length > 0 ? (
        <div className={estilos.campos}>
          {pide('fecha_servicio') ? (
            <CampoTexto
              etiqueta="Fecha de servicio"
              fecha
              valor={valores.fecha_servicio}
              alCambiar={cambiar('fecha_servicio')}
              mensajeError={error('fecha_servicio')}
              deshabilitado={ocupado}
            />
          ) : null}
          {pide('franja_id') ? (
            <Selector
              etiqueta="Franja"
              valor={valores.franja_id}
              opciones={franjas.map((f) => ({ valor: String(f.id), etiqueta: f.nombre }))}
              placeholder="Elige una opción"
              alCambiar={cambiar('franja_id')}
              mensajeError={error('franja_id')}
              deshabilitado={ocupado}
            />
          ) : null}
          {pide('mes') ? (
            <CampoTexto
              etiqueta="Mes"
              tipo="month"
              valor={valores.mes}
              alCambiar={cambiar('mes')}
              mensajeError={error('mes')}
              deshabilitado={ocupado}
            />
          ) : null}
          {pide('modo') ? (
            <Selector
              etiqueta="Modo"
              valor={valores.modo}
              opciones={MODOS_CONVENIOS}
              placeholder="Elige una opción"
              alCambiar={cambiar('modo')}
              mensajeError={error('modo')}
              deshabilitado={ocupado}
            />
          ) : null}
          {pide('motivo') ? (
            <CampoTexto
              etiqueta="Motivo"
              valor={valores.motivo}
              alCambiar={cambiar('motivo')}
              mensajeError={error('motivo')}
              deshabilitado={ocupado}
              maxLength={255}
            />
          ) : null}
        </div>
      ) : null}

      <ZonaCarga
        formatos={FORMATOS_TEXTO}
        archivo={archivo}
        detalle={archivo ? `${(archivo.size / 1024).toFixed(0)} KB` : undefined}
        mensajeError={errorArchivo}
        deshabilitado={ocupado}
        alElegirArchivo={elegirArchivo}
      />
      {errorArchivo ? (
        <p role="alert" className={`${estilos.error} texto-secundario`}>
          {errorArchivo}
        </p>
      ) : null}

      {errorGeneral ? (
        <Aviso tipo="Error" titulo="No se pudo subir" detalle={errorGeneral} />
      ) : null}

      {validando ? (
        <p role="status" className={`${estilos.progreso} texto-secundario`}>
          {trabajo.data?.avance?.total
            ? `Validando el archivo · ${trabajo.data.avance.hechas} de ${trabajo.data.avance.total} filas`
            : 'Validando el archivo…'}
        </p>
      ) : null}

      {rechazada ? (
        <Aviso
          tipo="Error"
          titulo="No se pudo cargar el archivo"
          detalle={resultado.mensaje_rechazo ?? 'El archivo no se pudo leer.'}
        >
          <Boton tipo="Secundario" texto="Subir otro archivo" alHacerClic={reiniciar} />
        </Aviso>
      ) : null}

      {fallido ? (
        <Aviso
          tipo="Error"
          titulo="No se pudo validar el archivo"
          detalle={
            trabajo.data?.ultimo_error
              ? `${trabajo.data.ultimo_error} Intenta de nuevo en unos minutos.`
              : 'Intenta de nuevo en unos minutos. Si sigue fallando, avisa a Administración TI.'
          }
        >
          <Boton tipo="Secundario" texto="Subir otro archivo" alHacerClic={reiniciar} />
        </Aviso>
      ) : null}

      {resultado?.tardia && listoParaRevisar ? (
        <Aviso
          tipo="Atencion"
          titulo="Carga tardía"
          detalle="El periodo está en revisión: esta carga se incluirá como dato tardío."
        />
      ) : null}

      <div className={estilos.acciones}>
        <Boton
          type="submit"
          texto="Revisar archivo"
          deshabilitado={ocupado || Boolean(listoParaRevisar)}
        />
        {alCancelar ? (
          <Boton
            tipo="Secundario"
            texto="Cancelar"
            deshabilitado={ocupado}
            alHacerClic={alCancelar}
          />
        ) : null}
      </div>
    </form>
  );
}
