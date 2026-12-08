import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla, SalirSinGuardar } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  DialogoConfirmacion,
  ParesClaveValor,
  Seccion,
  Selector,
  Tabla,
  useEstadoDeConsulta,
  useNotificaciones,
} from '../../components/ui/index.js';
import { formatearFechaHora, formatearFechaLarga } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import {
  claveIdempotenciaAleatoria,
  etiquetaCambio,
  etiquetaOrigen,
  formatearErrorApi,
  mesActualIso,
  useConvenio,
  useCrearConvenio,
  useEditarConvenio,
  useFranjasMedicos,
  useServiciosMedicos,
  useTerminarConvenio,
} from './api.js';
import estilos from './Convenios.module.css';

const OPCIONES_MENU = [
  { valor: 'normal', etiqueta: 'Normal' },
  { valor: 'vegetariano', etiqueta: 'Vegetariano' },
];

function estadoInicialDesdeConvenio(conv) {
  const mapaCupos = {};
  (conv?.cupos ?? []).forEach((c) => {
    mapaCupos[String(c.franja_id)] = String(c.cantidad);
  });
  return {
    documento: conv?.medico?.documento ?? '',
    nombre_completo: conv?.medico?.nombre_completo ?? '',
    mes: conv?.mes ?? mesActualIso(),
    servicio_medico: conv?.servicio_medico?.nombre ?? '',
    tipo_menu: conv?.tipo_menu ?? 'normal',
    observaciones: conv?.observaciones ?? '',
    cupos: mapaCupos,
    fechas_especiales: (conv?.fechas_especiales ?? []).map((fe) => fe.fecha),
    motivo: '',
  };
}

export function DetalleEditarConvenioPage({
  sesion,
  rolBase,
  menu,
  alSalir,
  tema,
  alCambiarTema,
  esNuevo = false,
  soloLectura = false,
}) {
  const { id } = useParams();
  const navegar = useNavigate();
  const { puede } = useSesion();
  const { notificar } = useNotificaciones();

  const rutaVolver = soloLectura ? '/hoteleria/medicos/convenios' : '/docencia/convenios';
  const puedeEditar = !soloLectura && puede('convenios.editar');

  const consulta = useConvenio(id, { habilitado: !esNuevo });
  const estadoConsulta = useEstadoDeConsulta(consulta);
  const convenio = consulta.data;

  const [editando, setEditando] = useState(esNuevo);
  const [form, setForm] = useState(() => estadoInicialDesdeConvenio(null));
  const [nuevaFecha, setNuevaFecha] = useState('');
  const [hayCambios, setHayCambios] = useState(false);
  const [guardadoDestino, setGuardadoDestino] = useState(null);
  const [errorForm, setErrorForm] = useState(null);
  const [dialogoTerminar, setDialogoTerminar] = useState(false);
  const [motivoTerminar, setMotivoTerminar] = useState('');
  const [errorDialogo, setErrorDialogo] = useState(null);

  const claveCrearRef = useRef(claveIdempotenciaAleatoria('conv-crear'));
  const claveTerminarRef = useRef(claveIdempotenciaAleatoria('conv-term'));

  const mesParaFranjas = editando ? form.mes : (convenio?.mes ?? mesActualIso());
  const consultaFranjas = useFranjasMedicos(mesParaFranjas);
  const franjas = consultaFranjas.data ?? [];
  const consultaServicios = useServiciosMedicos();
  const serviciosMedicos = consultaServicios.data?.elementos ?? [];

  const mutCrear = useCrearConvenio();
  const mutEditar = useEditarConvenio(id);
  const mutTerminar = useTerminarConvenio(id);

  useEffect(() => {
    if (guardadoDestino && !hayCambios) {
      navegar(guardadoDestino, { replace: true });
    }
  }, [guardadoDestino, hayCambios, navegar]);

  const abrirEdicion = () => {
    setForm(estadoInicialDesdeConvenio(convenio));
    setHayCambios(false);
    setErrorForm(null);
    setEditando(true);
  };

  const actualizarCampo = (campo, valor) => {
    setForm((prev) => ({ ...prev, [campo]: valor }));
    setHayCambios(true);
  };

  const actualizarCupo = (franjaId, valor) => {
    setForm((prev) => ({
      ...prev,
      cupos: { ...prev.cupos, [String(franjaId)]: valor },
    }));
    setHayCambios(true);
  };

  const agregarFechaEspecial = () => {
    const f = nuevaFecha.trim();
    if (!f) return;
    if (!form.fechas_especiales.includes(f)) {
      setForm((prev) => ({
        ...prev,
        fechas_especiales: [...prev.fechas_especiales, f].sort(),
      }));
      setHayCambios(true);
    }
    setNuevaFecha('');
  };

  const quitarFechaEspecial = (fecha) => {
    setForm((prev) => ({
      ...prev,
      fechas_especiales: prev.fechas_especiales.filter((x) => x !== fecha),
    }));
    setHayCambios(true);
  };

  const construirCuposPayload = () =>
    franjas
      .map((f) => ({
        franja_id: f.id,
        cantidad: Number(form.cupos[String(f.id)] || 0),
      }))
      .filter((c) => !Number.isNaN(c.cantidad));

  const alGuardar = async (e) => {
    e.preventDefault();
    setErrorForm(null);
    if (form.motivo.trim().length < 3) {
      setErrorForm('El motivo es obligatorio (mínimo 3 caracteres).');
      return;
    }

    try {
      if (esNuevo) {
        const creado = await mutCrear.mutateAsync({
          datos: {
            documento: form.documento.trim(),
            nombre_completo: form.nombre_completo.trim(),
            mes: form.mes,
            servicio_medico: form.servicio_medico.trim() || null,
            tipo_menu: form.tipo_menu,
            cupos: construirCuposPayload(),
            fechas_especiales: form.fechas_especiales.map((fecha) => ({ fecha })),
            observaciones: form.observaciones.trim() || null,
            motivo: form.motivo.trim(),
          },
          claveIdempotencia: claveCrearRef.current,
        });
        claveCrearRef.current = claveIdempotenciaAleatoria('conv-crear');
        setHayCambios(false);
        notificar({ mensaje: 'Convenio creado' });
        setGuardadoDestino(`/docencia/convenios/${creado.id}`);
      } else {
        await mutEditar.mutateAsync({
          version: convenio.version,
          servicio_medico: form.servicio_medico.trim() || null,
          tipo_menu: form.tipo_menu,
          cupos: construirCuposPayload(),
          fechas_especiales: form.fechas_especiales.map((fecha) => ({ fecha })),
          observaciones: form.observaciones.trim() || null,
          motivo: form.motivo.trim(),
        });
        setHayCambios(false);
        setEditando(false);
        notificar({ mensaje: 'Convenio actualizado' });
      }
    } catch (err) {
      setErrorForm(formatearErrorApi(err, 'No se pudo guardar el convenio.'));
    }
  };

  const alConfirmarTerminar = async () => {
    setErrorDialogo(null);
    if (motivoTerminar.trim().length < 3) {
      setErrorDialogo('El motivo para terminar es obligatorio (mínimo 3 caracteres).');
      return;
    }
    try {
      await mutTerminar.mutateAsync({
        motivo: motivoTerminar.trim(),
        claveIdempotencia: claveTerminarRef.current,
      });
      claveTerminarRef.current = claveIdempotenciaAleatoria('conv-term');
      setDialogoTerminar(false);
      setMotivoTerminar('');
      setErrorDialogo(null);
      notificar({ mensaje: 'Convenio terminado' });
    } catch (err) {
      setErrorDialogo(formatearErrorApi(err, 'No se pudo terminar el convenio.'));
    }
  };

  const titulo = esNuevo
    ? 'Nuevo convenio'
    : editando
      ? 'Editar convenio'
      : 'Detalle del convenio';

  const columnasCambios = [
    {
      clave: 'en',
      titulo: 'Fecha',
      render: (fila) => formatearFechaHora(fila.en),
    },
    {
      clave: 'cambio',
      titulo: 'Cambio',
      render: (fila) => etiquetaCambio(fila.cambio),
    },
    {
      clave: 'origen',
      titulo: 'Origen',
      render: (fila) => etiquetaOrigen(fila.origen),
    },
    {
      clave: 'usuario_nombre',
      titulo: 'Usuario',
      render: (fila) => fila.usuario_nombre ?? `Usuario #${fila.usuario_id}`,
    },
    {
      clave: 'motivo',
      titulo: 'Motivo',
      render: (fila) => fila.motivo ?? '—',
    },
  ];

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaVolver}
      horario="NoAplica"
      migas={[
        { texto: soloLectura ? 'Médicos y convenios' : 'Convenios del mes', a: rutaVolver },
        { texto: titulo },
      ]}
      titulo={titulo}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <SalirSinGuardar hayCambios={hayCambios && editando} />

      {errorForm ? (
        <Aviso tipo="Error" titulo="No se pudo completar la operación" detalle={errorForm} />
      ) : null}

      {!esNuevo && !estadoConsulta.listo ? (
        estadoConsulta.elemento
      ) : editando ? (
        <Seccion titulo={esNuevo ? 'Datos del nuevo convenio' : 'Editar datos del convenio'}>
          <form onSubmit={alGuardar} className={estilos.formulario}>
            <div className={estilos.rejilla}>
              <CampoTexto
                etiqueta="Documento de identidad"
                valor={form.documento}
                alCambiar={(v) => actualizarCampo('documento', v)}
                deshabilitado={!esNuevo}
                nombre="documento"
              />
              <CampoTexto
                etiqueta="Nombres y apellidos"
                valor={form.nombre_completo}
                alCambiar={(v) => actualizarCampo('nombre_completo', v)}
                deshabilitado={!esNuevo}
                nombre="nombre_completo"
              />
              <CampoTexto
                etiqueta="Mes"
                tipo="month"
                valor={form.mes}
                alCambiar={(v) => actualizarCampo('mes', v)}
                deshabilitado={!esNuevo}
                nombre="mes"
              />
              <CampoTexto
                etiqueta="Especialidad médica"
                valor={form.servicio_medico}
                alCambiar={(v) => actualizarCampo('servicio_medico', v)}
                opcional
                nombre="servicio_medico"
                list="lista-servicios-medicos"
              />
              <datalist id="lista-servicios-medicos">
                {serviciosMedicos.map((s) => (
                  <option key={s.id} value={s.nombre} />
                ))}
              </datalist>
              <Selector
                etiqueta="Tipo de menú"
                valor={form.tipo_menu}
                alCambiar={(v) => actualizarCampo('tipo_menu', v)}
                opciones={OPCIONES_MENU}
                nombre="tipo_menu"
              />
              <CampoTexto
                etiqueta="Observaciones"
                valor={form.observaciones}
                alCambiar={(v) => actualizarCampo('observaciones', v)}
                opcional
                nombre="observaciones"
              />
            </div>

            <div>
              <h3 className="texto-etiqueta">Cupos en días hábiles</h3>
              <div className={estilos.rejillaCupos}>
                {franjas.map((f) => (
                  <CampoTexto
                    key={f.id}
                    etiqueta={f.nombre}
                    tipo="number"
                    min="0"
                    max="31"
                    valor={form.cupos[String(f.id)] ?? '0'}
                    alCambiar={(v) => actualizarCupo(f.id, v)}
                    nombre={`cupo_${f.id}`}
                  />
                ))}
              </div>
            </div>

            <div>
              <h3 className="texto-etiqueta">Fechas especiales (almuerzo en fin de semana/festivo)</h3>
              <div className={estilos.filaAgregarFecha}>
                <CampoTexto
                  etiqueta="Agregar fecha especial"
                  fecha
                  valor={nuevaFecha}
                  alCambiar={setNuevaFecha}
                  opcional
                  nombre="nueva_fecha_especial"
                />
                <Boton
                  tipo="Secundario"
                  texto="Agregar fecha"
                  alHacerClic={agregarFechaEspecial}
                />
              </div>
              {form.fechas_especiales.length > 0 ? (
                <div className={estilos.listaFechas}>
                  {form.fechas_especiales.map((fe) => (
                    <span key={fe} className={estilos.etiquetaFecha}>
                      <span className="texto-dato">{formatearFechaLarga(fe)}</span>
                      <Boton
                        tipo="Secundario"
                        texto="Quitar"
                        alHacerClic={() => quitarFechaEspecial(fe)}
                      />
                    </span>
                  ))}
                </div>
              ) : null}
            </div>

            <CampoTexto
              etiqueta="Motivo del cambio"
              valor={form.motivo}
              alCambiar={(v) => actualizarCampo('motivo', v)}
              placeholder="Describa el motivo del registro o ajuste"
              nombre="motivo"
            />

            <div className={estilos.filaBotones}>
              <Boton
                tipo="Primario"
                type="submit"
                texto={esNuevo ? 'Guardar convenio' : 'Guardar cambios'}
                deshabilitado={mutCrear.isPending || mutEditar.isPending}
              />
              <Boton
                tipo="Secundario"
                texto="Cancelar"
                alHacerClic={() => {
                  setHayCambios(false);
                  if (esNuevo) {
                    navegar(rutaVolver);
                  } else {
                    setEditando(false);
                  }
                }}
              />
            </div>
          </form>
        </Seccion>
      ) : (
        <>
          <Seccion titulo="Resumen del convenio">
            {puedeEditar && convenio.estado === 'vigente' ? (
              <div className={estilos.barraAcciones}>
                <Boton tipo="Secundario" texto="Editar convenio" alHacerClic={abrirEdicion} />
                <Boton
                  tipo="Alerta"
                  texto="Terminar convenio"
                  alHacerClic={() => {
                    setErrorDialogo(null);
                    setMotivoTerminar('');
                    claveTerminarRef.current = claveIdempotenciaAleatoria('conv-term');
                    setDialogoTerminar(true);
                  }}
                />
              </div>
            ) : null}

            <ParesClaveValor
              pares={[
                { clave: 'Médico', valor: convenio.medico.nombre_completo },
                { clave: 'Documento', valor: convenio.medico.documento },
                { clave: 'Mes', valor: convenio.mes },
                { clave: 'Especialidad', valor: convenio.servicio_medico?.nombre ?? '—' },
                {
                  clave: 'Tipo de menú',
                  valor: convenio.tipo_menu === 'vegetariano' ? 'Vegetariano' : 'Normal',
                },
                {
                  clave: 'Estado',
                  valor: convenio.estado === 'terminado' ? 'Terminado' : 'Vigente',
                },
                { clave: 'Observaciones', valor: convenio.observaciones ?? '—' },
              ]}
            />
          </Seccion>

          <Seccion titulo="Cupos y consumo del mes">
            <ParesClaveValor
              pares={
                convenio.cupos.length > 0
                  ? convenio.cupos.map((c) => ({
                      clave: c.franja_nombre ?? `Franja ${c.franja_id}`,
                      valor: `${c.usadas} usadas de ${c.cantidad} hábiles`,
                    }))
                  : [{ clave: 'Cupos', valor: 'Sin cupos registrados' }]
              }
            />
          </Seccion>

          <Seccion titulo="Fechas especiales">
            {convenio.fechas_especiales.length > 0 ? (
              <div className={estilos.listaFechas}>
                {convenio.fechas_especiales.map((fe) => (
                  <span key={`${fe.fecha}-${fe.franja_id}`} className={estilos.etiquetaFecha}>
                    {formatearFechaLarga(fe.fecha)} · {fe.franja_nombre ?? 'Almuerzo'}
                  </span>
                ))}
              </div>
            ) : (
              <p className="texto-cuerpo">Sin fechas especiales registradas.</p>
            )}
          </Seccion>

          <Seccion titulo="Historial de cambios">
            {convenio.cambios?.length > 0 ? (
              <Tabla
                columnas={columnasCambios}
                filas={convenio.cambios}
                mapearAMovil={(fila) => ({
                  titulo: etiquetaCambio(fila.cambio),
                  detalle: `${formatearFechaHora(fila.en)} · ${etiquetaOrigen(fila.origen)} · ${fila.motivo ?? 'Sin motivo'}`,
                  valor: fila.usuario_nombre ?? `Usuario #${fila.usuario_id}`,
                })}
              />
            ) : (
              <p className="texto-cuerpo">Sin cambios registrados.</p>
            )}
          </Seccion>

          <DialogoConfirmacion
            abierto={dialogoTerminar}
            titulo="Terminar convenio"
            mensaje="El convenio pasará a estado terminado para este mes. Esta acción queda registrada en el historial."
            textoConfirmar="Sí, terminar convenio"
            tipoConfirmar="Alerta"
            alCancelar={() => {
              setErrorDialogo(null);
              setDialogoTerminar(false);
            }}
            alConfirmar={alConfirmarTerminar}
          >
            {errorDialogo ? (
              <Aviso tipo="Error" titulo="No se pudo terminar" detalle={errorDialogo} />
            ) : null}
            <CampoTexto
              etiqueta="Motivo"
              valor={motivoTerminar}
              alCambiar={setMotivoTerminar}
              placeholder="Ej. Finalizó rotación"
              nombre="motivo_terminar"
            />
          </DialogoConfirmacion>
        </>
      )}
    </Pantalla>
  );
}
