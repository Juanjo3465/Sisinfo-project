import { useRef, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate, useParams } from 'react-router';
import { api } from '../../api/cliente.js';
import { Pantalla } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  Cargando,
  Chip,
  DialogoConfirmacion,
  ErrorDeCarga,
  ParesClaveValor,
  Seccion,
} from '../../components/ui/index.js';
import { SalirSinGuardarSeguro } from './SalirSinGuardarSeguro.jsx';
import { fechaHoyBogota, formatearFechaHora } from './fechaHora.js';
import estilos from './Acceso.module.css';

const ETIQUETAS_CAMBIO = {
  creacion: 'Creación de usuario',
  edicion: 'Edición',
  cambio_de_rol: 'Cambio de rol',
  cambio_de_permisos: 'Cambio de permisos',
  desactivacion: 'Desactivación',
  reactivacion: 'Reactivación',
  restablecimiento: 'Restablecimiento de contraseña',
};

const ROLES_CATALOGO = [
  { codigo: 'nutricion', nombre: 'Nutrición' },
  { codigo: 'nutricion_lider', nombre: 'Nutrición · líder' },
  { codigo: 'enfermeria', nombre: 'Enfermería' },
  { codigo: 'enfermeria_lider', nombre: 'Enfermería · líder' },
  { codigo: 'contratista', nombre: 'Contratista' },
  { codigo: 'contratista_lider', nombre: 'Contratista · líder' },
  { codigo: 'docencia', nombre: 'Docencia' },
  { codigo: 'docencia_lider', nombre: 'Docencia · líder' },
  { codigo: 'hoteleria', nombre: 'Hotelería' },
  { codigo: 'hoteleria_lider', nombre: 'Hotelería · líder' },
  { codigo: 'admin_ti', nombre: 'Administración TI' },
];

function claveIdempotencia() {
  if (typeof crypto !== 'undefined' && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return `sgda-${Date.now()}-${Math.random().toString(36).slice(2, 10)}`;
}

export function DetalleEditarUsuarioPage({
  sesion,
  rolBase,
  menu,
  rutaActual = '/admin/usuarios',
  alSalir,
  tema,
  alCambiarTema,
  usuarioSesion,
  esNuevo = false,
}) {
  const { id } = useParams();
  const navegar = useNavigate();
  const qc = useQueryClient();

  const esAdmin = Boolean(usuarioSesion?.permisos?.includes('usuarios.administrar'));
  const rolGeneralLider = usuarioSesion?.rol_base ?? rolBase;

  const consulta = useQuery({
    queryKey: ['acceso', 'usuario', id],
    queryFn: () => api(`/usuarios/${id}`),
    enabled: !esNuevo && Boolean(id),
  });

  const detalle = consulta.data;

  const [borrador, setBorrador] = useState(null);
  const [errorForm, setErrorForm] = useState('');
  const [camposError, setCamposError] = useState({});
  const [exitoMsg, setExitoMsg] = useState('');
  const [mostrarDeshacer, setMostrarDeshacer] = useState(false);

  const [dialogoDesactivar, setDialogoDesactivar] = useState(false);
  const [motivoDesactivar, setMotivoDesactivar] = useState('');
  const [errorDesactivar, setErrorDesactivar] = useState('');
  const [dialogoRestablecer, setDialogoRestablecer] = useState(false);
  const [modoRestablecer, setModoRestablecer] = useState('enlace');
  const [motivoRestablecer, setMotivoRestablecer] = useState('');
  const [errorRestablecer, setErrorRestablecer] = useState('');

  const clavesIdemRef = useRef({
    crear: claveIdempotencia(),
    desactivar: claveIdempotencia(),
    reactivar: claveIdempotencia(),
    restablecer: claveIdempotencia(),
  });

  const form = {
    usuario: borrador?.usuario ?? detalle?.usuario ?? '',
    nombre_completo: borrador?.nombre_completo ?? detalle?.nombre_completo ?? '',
    documento: borrador?.documento ?? detalle?.documento ?? '',
    correo: borrador?.correo ?? detalle?.correo ?? '',
    telefono: borrador?.telefono ?? detalle?.telefono ?? '',
    cargo: borrador?.cargo ?? detalle?.cargo ?? '',
    dependencia: borrador?.dependencia ?? detalle?.dependencia ?? '',
    rol:
      borrador?.rol ??
      detalle?.rol?.codigo ??
      (esNuevo && !esAdmin ? rolGeneralLider : 'nutricion'),
    acceso_desde: borrador?.acceso_desde ?? detalle?.acceso_desde ?? fechaHoyBogota(),
    acceso_hasta: borrador?.acceso_hasta ?? detalle?.acceso_hasta ?? '',
    puedeCancelarDietas:
      borrador?.puedeCancelarDietas ??
      Boolean(detalle?.permisos_extra?.includes('dietas.cancelar')),
    motivo: borrador?.motivo ?? '',
  };

  const actualizar = (campo, valor) => {
    setBorrador((prev) => ({ ...(prev ?? {}), [campo]: valor }));
  };

  const puedeEditar = esNuevo || esAdmin;
  const esPropioUsuario = Boolean(
    !esNuevo && detalle?.id && usuarioSesion?.id && detalle.id === usuarioSesion.id
  );
  const esNutricion = form.rol === 'nutricion' || form.rol === 'nutricion_lider';

  const mutCrear = useMutation({
    mutationFn: (cuerpo) =>
      api('/usuarios', {
        metodo: 'POST',
        cuerpo,
        claveIdempotencia: clavesIdemRef.current.crear,
      }),
    onSuccess: (creado) => {
      clavesIdemRef.current.crear = claveIdempotencia();
      qc.invalidateQueries({ queryKey: ['acceso', 'usuarios'] });
      navegar(`/admin/usuarios/${creado.id}`, { replace: true });
    },
    onError: (err) => {
      setErrorForm(err?.message || 'No se pudo crear el usuario.');
      setCamposError(err?.campos ?? {});
    },
  });

  const mutEditar = useMutation({
    mutationFn: (cuerpo) =>
      api(`/usuarios/${id}`, {
        metodo: 'PATCH',
        cuerpo,
      }),
    onSuccess: (actualizado) => {
      setErrorForm('');
      setCamposError({});
      setBorrador(null);
      setExitoMsg('Cambios guardados.');
      qc.setQueryData(['acceso', 'usuario', id], actualizado);
      qc.invalidateQueries({ queryKey: ['acceso', 'usuarios'] });
    },
    onError: (err) => {
      setExitoMsg('');
      setErrorForm(err?.message || 'No se pudieron guardar los cambios.');
      setCamposError(err?.campos ?? {});
    },
  });

  const mutDesactivar = useMutation({
    mutationFn: (motivo) =>
      api(`/usuarios/${id}/desactivar`, {
        metodo: 'POST',
        cuerpo: { motivo },
        claveIdempotencia: clavesIdemRef.current.desactivar,
      }),
    onSuccess: (actualizado) => {
      clavesIdemRef.current.desactivar = claveIdempotencia();
      setDialogoDesactivar(false);
      setMotivoDesactivar('');
      setErrorDesactivar('');
      setMostrarDeshacer(true);
      setExitoMsg('Cuenta desactivada.');
      qc.setQueryData(['acceso', 'usuario', id], actualizado);
      qc.invalidateQueries({ queryKey: ['acceso', 'usuarios'] });
    },
    onError: (err) => {
      setDialogoDesactivar(false);
      setErrorForm(err?.message || 'No se pudo desactivar la cuenta.');
    },
  });

  const mutReactivar = useMutation({
    mutationFn: () =>
      api(`/usuarios/${id}/reactivar`, {
        metodo: 'POST',
        claveIdempotencia: clavesIdemRef.current.reactivar,
      }),
    onSuccess: (actualizado) => {
      clavesIdemRef.current.reactivar = claveIdempotencia();
      setErrorForm('');
      setMostrarDeshacer(false);
      setExitoMsg('Cuenta reactivada.');
      qc.setQueryData(['acceso', 'usuario', id], actualizado);
      qc.invalidateQueries({ queryKey: ['acceso', 'usuarios'] });
    },
    onError: (err) => {
      setExitoMsg('');
      setErrorForm(err?.message || 'No se pudo reactivar la cuenta.');
    },
  });

  const mutRestablecer = useMutation({
    mutationFn: ({ modo, motivo }) =>
      api(`/usuarios/${id}/restablecer-contrasena`, {
        metodo: 'POST',
        cuerpo: { modo, motivo },
        claveIdempotencia: clavesIdemRef.current.restablecer,
      }),
    onSuccess: () => {
      clavesIdemRef.current.restablecer = claveIdempotencia();
      setDialogoRestablecer(false);
      setMotivoRestablecer('');
      setErrorRestablecer('');
      setExitoMsg('Contraseña restablecida y enviada por correo.');
      qc.invalidateQueries({ queryKey: ['acceso', 'usuario', id] });
    },
    onError: (err) => {
      setDialogoRestablecer(false);
      setErrorForm(err?.message || 'No se pudo restablecer la contraseña.');
    },
  });

  const manejarGuardar = (e) => {
    e.preventDefault();
    setErrorForm('');
    setCamposError({});
    setExitoMsg('');
    const permisos_extra = esNutricion && form.puedeCancelarDietas ? ['dietas.cancelar'] : [];

    if (esNuevo) {
      mutCrear.mutate({
        usuario: form.usuario.trim(),
        nombre_completo: form.nombre_completo.trim(),
        documento: form.documento.trim(),
        correo: form.correo.trim(),
        telefono: form.telefono.trim() || null,
        cargo: form.cargo.trim() || null,
        dependencia: form.dependencia.trim() || null,
        rol: esAdmin ? form.rol : rolGeneralLider,
        acceso_desde: form.acceso_desde,
        acceso_hasta: form.acceso_hasta || null,
        permisos_extra,
        motivo: form.motivo.trim(),
      });
      return;
    }

    mutEditar.mutate({
      nombre_completo: form.nombre_completo.trim(),
      correo: form.correo.trim(),
      telefono: form.telefono.trim() || null,
      cargo: form.cargo.trim() || null,
      dependencia: form.dependencia.trim() || null,
      rol: form.rol,
      acceso_desde: form.acceso_desde,
      acceso_hasta: form.acceso_hasta || null,
      limpiar_acceso_hasta: !form.acceso_hasta,
      permisos_extra,
      version: detalle.version,
      motivo: form.motivo.trim(),
    });
  };

  const rolesVisibles = esAdmin
    ? ROLES_CATALOGO
    : ROLES_CATALOGO.filter((r) => r.codigo === rolGeneralLider);

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual}
      horario="NoAplica"
      migas={[{ texto: 'Usuarios', a: '/admin/usuarios' }]}
      destinoVolver="/admin/usuarios"
      titulo={esNuevo ? 'Nuevo usuario' : esAdmin ? 'Detalle del usuario' : 'Detalle del usuario'}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <SalirSinGuardarSeguro hayCambios={Boolean(borrador)} />

      {!esNuevo && consulta.isLoading ? (
        <Cargando mensaje="Cargando usuario…" />
      ) : !esNuevo && consulta.isError ? (
        <ErrorDeCarga
          titulo="No se pudo cargar el usuario"
          alReintentar={() => consulta.refetch()}
        />
      ) : (
        <>
          {errorForm ? <Aviso tipo="Error" titulo={errorForm} /> : null}
          {exitoMsg ? (
            <Aviso tipo="Info" titulo={exitoMsg}>
              {mostrarDeshacer ? (
                <div className={estilos.filaAcciones}>
                  <Boton
                    tipo="Secundario"
                    texto="Deshacer"
                    alHacerClic={() => mutReactivar.mutate()}
                  />
                </div>
              ) : null}
            </Aviso>
          ) : null}

          <Seccion
            titulo={
              esNuevo ? 'Creación de usuario' : esAdmin ? 'Editar usuario' : 'Datos del usuario'
            }
          >
            <form onSubmit={manejarGuardar} className={estilos.formulario} noValidate>
              <div className={estilos.rejillaFormulario}>
                <CampoTexto
                  etiqueta="Usuario"
                  nombre="usuario"
                  valor={form.usuario}
                  alCambiar={(v) => actualizar('usuario', v)}
                  deshabilitado={!esNuevo}
                  mensajeError={camposError.usuario}
                />
                <CampoTexto
                  etiqueta="Documento"
                  nombre="documento"
                  valor={form.documento}
                  alCambiar={(v) => actualizar('documento', v)}
                  deshabilitado={!esNuevo}
                  mensajeError={camposError.documento}
                />
                <CampoTexto
                  etiqueta="Nombre completo"
                  nombre="nombre_completo"
                  valor={form.nombre_completo}
                  alCambiar={(v) => actualizar('nombre_completo', v)}
                  deshabilitado={!puedeEditar}
                  mensajeError={camposError.nombre_completo}
                />
                <CampoTexto
                  etiqueta="Correo institucional"
                  nombre="correo"
                  tipo="email"
                  valor={form.correo}
                  alCambiar={(v) => actualizar('correo', v)}
                  deshabilitado={!puedeEditar}
                  mensajeError={camposError.correo}
                />
                <CampoTexto
                  etiqueta="Teléfono"
                  nombre="telefono"
                  valor={form.telefono}
                  alCambiar={(v) => actualizar('telefono', v)}
                  deshabilitado={!puedeEditar}
                  opcional
                />
                <CampoTexto
                  etiqueta="Cargo"
                  nombre="cargo"
                  valor={form.cargo}
                  alCambiar={(v) => actualizar('cargo', v)}
                  deshabilitado={!puedeEditar}
                  opcional
                />
                <CampoTexto
                  etiqueta="Dependencia"
                  nombre="dependencia"
                  valor={form.dependencia}
                  alCambiar={(v) => actualizar('dependencia', v)}
                  deshabilitado={!puedeEditar}
                  opcional
                />
                <div>
                  <label htmlFor="selector-rol" className="texto-etiqueta">
                    Rol
                  </label>
                  <select
                    id="selector-rol"
                    value={form.rol}
                    disabled={!puedeEditar || (!esAdmin && esNuevo) || esPropioUsuario}
                    onChange={(e) => actualizar('rol', e.target.value)}
                  >
                    {rolesVisibles.map((r) => (
                      <option key={r.codigo} value={r.codigo}>
                        {r.nombre}
                      </option>
                    ))}
                  </select>
                </div>
                <CampoTexto
                  etiqueta="Acceso desde"
                  nombre="acceso_desde"
                  fecha
                  valor={form.acceso_desde}
                  alCambiar={(v) => actualizar('acceso_desde', v)}
                  deshabilitado={!puedeEditar}
                />
                <CampoTexto
                  etiqueta="Acceso hasta"
                  nombre="acceso_hasta"
                  fecha
                  valor={form.acceso_hasta}
                  alCambiar={(v) => actualizar('acceso_hasta', v)}
                  deshabilitado={!puedeEditar}
                  opcional
                  mensajeError={camposError.acceso_hasta}
                />
              </div>

              {esNutricion ? (
                <div>
                  <label>
                    <input
                      type="checkbox"
                      checked={form.puedeCancelarDietas}
                      disabled={!puedeEditar}
                      onChange={(e) => actualizar('puedeCancelarDietas', e.target.checked)}
                    />{' '}
                    Puede cancelar dietas
                  </label>
                </div>
              ) : null}

              {puedeEditar ? (
                <CampoTexto
                  etiqueta="Motivo del cambio"
                  nombre="motivo"
                  valor={form.motivo}
                  alCambiar={(v) => actualizar('motivo', v)}
                  placeholder="Ej. Caso 4521 mesa de ayuda"
                  mensajeError={camposError.motivo}
                />
              ) : null}

              {puedeEditar ? (
                <div className={estilos.filaAcciones}>
                  <Boton
                    type="submit"
                    tipo="Primario"
                    texto={
                      mutCrear.isPending || mutEditar.isPending
                        ? 'Guardando…'
                        : esNuevo
                          ? 'Crear usuario'
                          : 'Guardar cambios'
                    }
                    deshabilitado={mutCrear.isPending || mutEditar.isPending}
                  />
                  {!esNuevo && esAdmin ? (
                    <>
                      <Boton
                        tipo="Secundario"
                        texto="Restablecer contraseña"
                        alHacerClic={() => {
                          setErrorRestablecer('');
                          setDialogoRestablecer(true);
                        }}
                      />
                      {detalle?.estado === 'activo' ? (
                        !esPropioUsuario ? (
                          <Boton
                            tipo="Alerta"
                            texto="Desactivar usuario"
                            alHacerClic={() => {
                              setErrorDesactivar('');
                              setDialogoDesactivar(true);
                            }}
                          />
                        ) : null
                      ) : (
                        <Boton
                          tipo="Secundario"
                          texto="Reactivar usuario"
                          alHacerClic={() => mutReactivar.mutate()}
                        />
                      )}
                    </>
                  ) : null}
                </div>
              ) : null}
            </form>
          </Seccion>

          {!esNuevo && detalle ? (
            <Seccion titulo="Estado y actividad">
              <ParesClaveValor
                pares={[
                  {
                    clave: 'Estado',
                    valor: (
                      <Chip
                        texto={detalle.estado === 'activo' ? 'Activo' : 'Desactivado'}
                        tipo={detalle.estado === 'activo' ? 'EnLinea' : 'Cambio'}
                      />
                    ),
                  },
                  { clave: 'Último ingreso', valor: formatearFechaHora(detalle.ultimo_ingreso) },
                  {
                    clave: 'Último cambio de contraseña',
                    valor: formatearFechaHora(detalle.contrasena_cambiada_en),
                  },
                ]}
              />
            </Seccion>
          ) : null}

          {!esNuevo &&
          Array.isArray(detalle?.ultimos_cambios) &&
          detalle.ultimos_cambios.length > 0 ? (
            <Seccion titulo="Últimos cambios">
              <ParesClaveValor
                pares={detalle.ultimos_cambios.map((c) => ({
                  clave: `${ETIQUETAS_CAMBIO[c.accion] ?? c.accion} · ${formatearFechaHora(c.en)}`,
                  valor: c.motivo,
                }))}
              />
            </Seccion>
          ) : null}

          <DialogoConfirmacion
            abierto={dialogoDesactivar}
            titulo="Desactivar usuario"
            mensaje="Al desactivar la cuenta se cerrarán sus sesiones activas sin perder su historial."
            textoConfirmar="Desactivar"
            tipoConfirmar="Alerta"
            alCancelar={() => {
              setErrorDesactivar('');
              setDialogoDesactivar(false);
            }}
            alConfirmar={() => {
              const motivo = motivoDesactivar.trim();
              if (motivo.length < 3) {
                setErrorDesactivar('Ingresa un motivo de al menos 3 caracteres.');
                return;
              }
              mutDesactivar.mutate(motivo);
            }}
          >
            <CampoTexto
              etiqueta="Motivo de desactivación"
              nombre="motivo_desactivar"
              valor={motivoDesactivar}
              alCambiar={(v) => {
                setMotivoDesactivar(v);
                if (errorDesactivar) setErrorDesactivar('');
              }}
              mensajeError={errorDesactivar}
            />
          </DialogoConfirmacion>

          <DialogoConfirmacion
            abierto={dialogoRestablecer}
            titulo="Restablecer contraseña"
            mensaje="Se cerrarán todas las sesiones activas de este usuario."
            textoConfirmar="Restablecer"
            tipoConfirmar="Primario"
            alCancelar={() => {
              setErrorRestablecer('');
              setDialogoRestablecer(false);
            }}
            alConfirmar={() => {
              const motivo = motivoRestablecer.trim();
              if (motivo.length < 3) {
                setErrorRestablecer('Ingresa un motivo de al menos 3 caracteres.');
                return;
              }
              mutRestablecer.mutate({
                modo: modoRestablecer,
                motivo,
              });
            }}
          >
            <div className={estilos.formulario}>
              <div>
                <label htmlFor="modo-restablecer" className="texto-etiqueta">
                  Modo
                </label>
                <select
                  id="modo-restablecer"
                  value={modoRestablecer}
                  onChange={(e) => setModoRestablecer(e.target.value)}
                >
                  <option value="enlace">Enviar enlace por correo</option>
                  <option value="temporal">Contraseña temporal por correo</option>
                </select>
              </div>
              <CampoTexto
                etiqueta="Motivo"
                nombre="motivo_restablecer"
                valor={motivoRestablecer}
                alCambiar={(v) => {
                  setMotivoRestablecer(v);
                  if (errorRestablecer) setErrorRestablecer('');
                }}
                mensajeError={errorRestablecer}
              />
            </div>
          </DialogoConfirmacion>
        </>
      )}
    </Pantalla>
  );
}
