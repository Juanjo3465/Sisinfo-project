import { useMemo, useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, useNavigate } from 'react-router';
import { api } from '../../api/cliente.js';
import { CLAVE_SESION } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import { SalirSinGuardarSeguro } from './SalirSinGuardarSeguro.jsx';
import {
  Aviso,
  Boton,
  CampoTexto,
  Cargando,
  ErrorDeCarga,
  ParesClaveValor,
  Seccion,
} from '../../components/ui/index.js';
import { RequisitosContrasena } from './RequisitosContrasena.jsx';
import { Campana } from '../inicio/index.js';
import { formatearFechaHora } from './fechaHora.js';
import { cumplePoliticaContrasena } from './politicaContrasena.js';
import estilos from './Acceso.module.css';

export function MiCuentaPage({
  sesion,
  rolBase,
  menu,
  rutaActual = '/cuenta',
  alSalir,
  tema,
  alCambiarTema,
  usuarioSesion,
}) {
  const qc = useQueryClient();
  const navegar = useNavigate();

  const consulta = useQuery({
    queryKey: ['acceso', 'cuenta'],
    queryFn: () => api('/cuenta'),
  });

  const cuenta = consulta.data;
  const forzarCambio = Boolean(
    usuarioSesion?.debe_cambiar_contrasena || cuenta?.debe_cambiar_contrasena
  );

  // Estado formulario información personal (null = sin edición local)
  const [borradorInfo, setBorradorInfo] = useState(null);
  const [errorInfo, setErrorInfo] = useState('');
  const [exitoInfo, setExitoInfo] = useState('');
  const [camposInfo, setCamposInfo] = useState({});

  const correo = borradorInfo?.correo ?? cuenta?.correo ?? '';
  const telefono = borradorInfo?.telefono ?? cuenta?.telefono ?? '';
  const cargo = borradorInfo?.cargo ?? cuenta?.cargo ?? '';

  const actualizarCampoInfo = (campo, valor) => {
    setBorradorInfo((prev) => ({
      correo: prev?.correo ?? cuenta?.correo ?? '',
      telefono: prev?.telefono ?? cuenta?.telefono ?? '',
      cargo: prev?.cargo ?? cuenta?.cargo ?? '',
      [campo]: valor,
    }));
  };

  const hayCambiosInfo = useMemo(() => {
    if (!cuenta || !borradorInfo) return false;
    return (
      correo !== (cuenta.correo ?? '') ||
      telefono !== (cuenta.telefono ?? '') ||
      cargo !== (cuenta.cargo ?? '')
    );
  }, [cuenta, borradorInfo, correo, telefono, cargo]);

  // Estado formulario cambio de contraseña
  const [contrasenaActual, setContrasenaActual] = useState('');
  const [contrasenaNueva, setContrasenaNueva] = useState('');
  const [confirmacion, setConfirmacion] = useState('');
  const [errorClave, setErrorClave] = useState('');
  const [exitoClave, setExitoClave] = useState('');
  const [camposClave, setCamposClave] = useState({});

  const hayCambiosClave = Boolean(contrasenaActual || contrasenaNueva || confirmacion);

  const mutInfo = useMutation({
    mutationFn: (datos) => api('/cuenta', { metodo: 'PATCH', cuerpo: datos }),
    onSuccess: (nuevaCuenta) => {
      setErrorInfo('');
      setCamposInfo({});
      setBorradorInfo(null);
      qc.setQueryData(['acceso', 'cuenta'], nuevaCuenta);
      setExitoInfo('Información personal actualizada');
    },
    onError: (err) => {
      setExitoInfo('');
      setErrorInfo(err?.message || 'No se pudo actualizar la información.');
      setCamposInfo(err?.campos ?? {});
    },
  });

  const mutClave = useMutation({
    mutationFn: (datos) => api('/cuenta/contrasena', { metodo: 'PATCH', cuerpo: datos }),
    onSuccess: async () => {
      setErrorClave('');
      setCamposClave({});
      setContrasenaActual('');
      setContrasenaNueva('');
      setConfirmacion('');
      await Promise.all([
        qc.invalidateQueries({ queryKey: CLAVE_SESION }),
        qc.invalidateQueries({ queryKey: ['acceso', 'cuenta'] }),
      ]);
      setExitoClave('Contraseña actualizada');
      if (forzarCambio) {
        navegar(usuarioSesion?.pantalla_inicio ?? '/', { replace: true });
      }
    },
    onError: (err) => {
      setExitoClave('');
      setErrorClave(err?.message || 'No se pudo cambiar la contraseña.');
      setCamposClave(err?.campos ?? {});
    },
  });

  const guardarInfo = (e) => {
    e.preventDefault();
    if (!cuenta) return;
    setErrorInfo('');
    setCamposInfo({});
    mutInfo.mutate({
      correo: correo.trim(),
      telefono: telefono.trim() || null,
      cargo: cargo.trim() || null,
      version: cuenta.version,
    });
  };

  const guardarClave = (e) => {
    e.preventDefault();
    setErrorClave('');
    setCamposClave({});
    if (!contrasenaActual) {
      setCamposClave({ contrasena_actual: 'Ingresa tu contraseña actual.' });
      return;
    }
    if (!cumplePoliticaContrasena(contrasenaNueva)) {
      setErrorClave('La nueva contraseña no cumple todos los requisitos.');
      return;
    }
    if (contrasenaNueva !== confirmacion) {
      setCamposClave({ confirmacion: 'Las contraseñas no coinciden.' });
      return;
    }
    mutClave.mutate({
      contrasena_actual: contrasenaActual,
      contrasena_nueva: contrasenaNueva,
    });
  };

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={forzarCambio ? { ...menu, secciones: [], pestanasMovil: [], masMovil: [] } : menu}
      slotCampana={forzarCambio ? undefined : <Campana rolBase={rolBase} />}
      rutaActual={rutaActual}
      horario="NoAplica"
      titulo="Mi cuenta"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <SalirSinGuardarSeguro hayCambios={hayCambiosInfo || hayCambiosClave} />

      {forzarCambio ? (
        <Aviso
          tipo="Atencion"
          titulo="Debes cambiar tu contraseña antes de continuar."
          detalle="Tu cuenta tiene una contraseña temporal o inicial. Define una nueva contraseña para acceder al resto del sistema."
        />
      ) : null}

      {consulta.isLoading ? (
        <Cargando mensaje="Cargando información de la cuenta…" />
      ) : consulta.isError ? (
        <ErrorDeCarga
          titulo="No se pudo cargar tu cuenta"
          alReintentar={() => consulta.refetch()}
        />
      ) : (
        <>
          <Seccion titulo="Información personal">
            <Aviso
              tipo="Info"
              titulo="Rol y área"
              detalle="Si están mal, pídele el cambio al administrador del sistema."
            />
            {errorInfo ? <Aviso tipo="Error" titulo={errorInfo} /> : null}
            {exitoInfo ? <Aviso tipo="Info" titulo={exitoInfo} /> : null}
            <form onSubmit={guardarInfo} className={estilos.formulario} noValidate>
              <div className={estilos.rejillaFormulario}>
                <CampoTexto
                  etiqueta="Nombre completo"
                  nombre="nombre_completo"
                  valor={cuenta.nombre_completo ?? ''}
                  deshabilitado
                  ayuda="Lo cambia Administración TI."
                />
                <CampoTexto
                  etiqueta="Documento"
                  nombre="documento"
                  valor={cuenta.documento ?? ''}
                  deshabilitado
                  ayuda="Lo cambia Administración TI."
                />
                <CampoTexto
                  etiqueta="Rol"
                  nombre="rol"
                  valor={cuenta.rol?.nombre ?? ''}
                  deshabilitado
                />
                <CampoTexto
                  etiqueta="Dependencia"
                  nombre="dependencia"
                  valor={cuenta.dependencia ?? 'Sin asignar'}
                  deshabilitado
                />
                <CampoTexto
                  etiqueta="Correo institucional"
                  nombre="correo"
                  tipo="email"
                  valor={correo}
                  alCambiar={(v) => actualizarCampoInfo('correo', v)}
                  mensajeError={camposInfo.correo}
                />
                <CampoTexto
                  etiqueta="Teléfono"
                  nombre="telefono"
                  valor={telefono}
                  alCambiar={(v) => actualizarCampoInfo('telefono', v)}
                  opcional
                  mensajeError={camposInfo.telefono}
                />
                <CampoTexto
                  etiqueta="Cargo"
                  nombre="cargo"
                  valor={cargo}
                  alCambiar={(v) => actualizarCampoInfo('cargo', v)}
                  opcional
                  mensajeError={camposInfo.cargo}
                />
              </div>
              <div className={estilos.filaAcciones}>
                <Boton
                  type="submit"
                  tipo="Primario"
                  texto={mutInfo.isPending ? 'Guardando…' : 'Guardar información'}
                  deshabilitado={mutInfo.isPending || !hayCambiosInfo}
                />
              </div>
            </form>
          </Seccion>

          <Seccion titulo="Cuenta y acceso">
            <ParesClaveValor
              pares={[
                { clave: 'Usuario', valor: cuenta.usuario },
                { clave: 'Activa desde', valor: cuenta.acceso_desde ?? 'Sin registro' },
                {
                  clave: 'Último cambio de contraseña',
                  valor: formatearFechaHora(cuenta.contrasena_cambiada_en),
                },
                { clave: 'Último ingreso', valor: formatearFechaHora(cuenta.ultimo_ingreso) },
              ]}
            />
          </Seccion>

          <Seccion titulo="Cambiar contraseña">
            <Aviso
              tipo="Info"
              titulo="Al cambiar tu contraseña se cerrarán las sesiones abiertas en otros equipos."
            />
            {errorClave ? <Aviso tipo="Error" titulo={errorClave} /> : null}
            {exitoClave ? <Aviso tipo="Info" titulo={exitoClave} /> : null}
            <form onSubmit={guardarClave} className={estilos.formulario} noValidate>
              <div className={estilos.rejillaFormulario}>
                <div>
                  <CampoTexto
                    etiqueta="Contraseña actual"
                    nombre="contrasena_actual"
                    tipo="password"
                    valor={contrasenaActual}
                    alCambiar={setContrasenaActual}
                    mensajeError={camposClave.contrasena_actual}
                    autoComplete="current-password"
                  />
                  <Link to="/recuperar-contrasena" className={estilos.enlaceSecundario}>
                    ¿Olvidaste tu contraseña?
                  </Link>
                </div>
                <div />
                <CampoTexto
                  etiqueta="Nueva contraseña"
                  nombre="contrasena_nueva"
                  tipo="password"
                  valor={contrasenaNueva}
                  alCambiar={setContrasenaNueva}
                  mensajeError={camposClave.contrasena_nueva}
                  autoComplete="new-password"
                />
                <CampoTexto
                  etiqueta="Confirmar contraseña"
                  nombre="confirmacion"
                  tipo="password"
                  valor={confirmacion}
                  alCambiar={setConfirmacion}
                  mensajeError={camposClave.confirmacion}
                  autoComplete="new-password"
                />
              </div>
              <RequisitosContrasena clave={contrasenaNueva} />
              <div className={estilos.filaAcciones}>
                <Boton
                  type="submit"
                  tipo="Primario"
                  texto={mutClave.isPending ? 'Guardando…' : 'Cambiar contraseña'}
                  deshabilitado={mutClave.isPending}
                />
              </div>
            </form>
          </Seccion>
        </>
      )}
    </Pantalla>
  );
}
