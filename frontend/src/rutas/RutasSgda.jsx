import { useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router';
import { api, EVENTO_NO_AUTORIZADO } from '../api/cliente.js';
import { ConPermiso, useSesion } from '../api/sesion.jsx';
import { Cargando, ErrorDeCarga } from '../components/ui/EstadosComunes/EstadosComunes.jsx';
import { useTema } from '../ContextoTema.jsx';
import {
  DetalleEditarUsuarioPage,
  HistorialUsuariosPage,
  IngresoPage,
  InicioAdminPage,
  MiCuentaPage,
  RecuperarContrasenaPage,
  RestablecerContrasenaPage,
  RolesPermisosPage,
  UsuariosPage,
} from '../features/acceso/index.js';
import {
  IncrementoPreciosPage,
  NuevaEditarMenuPage,
  NuevoContratoPage,
  ParametrosPage,
  ReglasFranjasPage,
} from '../features/parametros/index.js';
import {
  CargarExcelConveniosPage,
  DetalleEditarConvenioPage,
} from '../features/convenios/index.js';
import {
  ComidasDelMedicoPage,
  DetalleEditarComidaMedicoPage,
  RegistrarComidaMedicoPage,
} from '../features/consumos_medicos/index.js';
import {
  AprobacionCierrePage,
  BandejaNovedadesPage,
  DetalleAjustePage,
  DetallePeriodoPage,
  DetalleResolverNovedadPage,
  HistorialAjustesPage,
  NuevoAjustePage,
} from '../features/cierre/index.js';
import { obtenerMenuRol } from './menus.js';
import { PaginaComponentes } from './PaginaComponentes.jsx';
import { PaginaProvisional } from './PaginaProvisional.jsx';
import { NoEncontrado, SinPermiso } from './PaginasEstadoRuta.jsx';
import { RUTAS_POR_ROL } from './rutasPorRol.js';
import { VISTAS_POR_RUTA } from './vistas.js';
import estilos from './Rutas.module.css';

export function RutasSgda({ tema: temaProp, alCambiarTema: alCambiarTemaProp } = {}) {
  const { tema: temaCtx, alternarTema } = useTema();
  const tema = temaProp ?? temaCtx;
  const alCambiarTema = alCambiarTemaProp ?? alternarTema;
  const navegar = useNavigate();
  const ubicacion = useLocation();
  const qc = useQueryClient();
  const esRutaPublica = ['/ingreso', '/recuperar-contrasena', '/restablecer-contrasena'].includes(
    ubicacion.pathname
  );
  const { usuario, isLoading, isError, error, errorUpdatedAt, refetch, puede } = useSesion({
    habilitado: !esRutaPublica,
  });

  useEffect(() => {
    const manejar401 = (e) => {
      if (esRutaPublica) return;
      const volver = encodeURIComponent(e.detail?.volver ?? '/');
      navegar(`/ingreso?volver=${volver}`, { replace: true });
    };
    window.addEventListener(EVENTO_NO_AUTORIZADO, manejar401);
    return () => window.removeEventListener(EVENTO_NO_AUTORIZADO, manejar401);
  }, [navegar, esRutaPublica]);

  const alSalir = async () => {
    try {
      await api('/auth/logout', { metodo: 'POST' });
    } catch {
      // Si la sesión ya expiró en el servidor, igual limpiamos el estado local
    }
    qc.clear();
    navegar('/ingreso', { replace: true });
  };

  if (isLoading && !esRutaPublica && ubicacion.pathname !== '/_componentes') {
    return (
      <main className={estilos.contenedor}>
        <Cargando mensaje="Cargando sesión…" />
      </main>
    );
  }

  if (
    isError &&
    error?.estado !== 401 &&
    !esRutaPublica &&
    ubicacion.pathname !== '/_componentes'
  ) {
    return (
      <main className={estilos.contenedor}>
        <ErrorDeCarga
          titulo="No se pudo verificar la sesión"
          hora={errorUpdatedAt ? new Date(errorUpdatedAt) : undefined}
          alReintentar={() => refetch()}
        />
      </main>
    );
  }

  const rolBase = usuario ? (usuario.rol_base ?? usuario.rol) : null;
  const menu = rolBase ? obtenerMenuRol(rolBase, puede) : null;
  const sesionTexto = usuario ? `${menu.nombreRol} · ${usuario.nombre}` : '';
  const rutaInicio = usuario?.pantalla_inicio ?? menu?.inicio ?? '/ingreso';
  const rutasRol = rolBase ? (RUTAS_POR_ROL[rolBase] ?? []) : [];

  if (
    usuario?.debe_cambiar_contrasena &&
    !esRutaPublica &&
    ubicacion.pathname !== '/cuenta' &&
    ubicacion.pathname !== '/cuenta/cambiar-contrasena' &&
    ubicacion.pathname !== '/_componentes'
  ) {
    return <Navigate to="/cuenta/cambiar-contrasena" replace />;
  }

  return (
    <Routes>
      <Route path="/ingreso" element={<IngresoPage />} />
      <Route path="/recuperar-contrasena" element={<RecuperarContrasenaPage />} />
      <Route path="/restablecer-contrasena" element={<RestablecerContrasenaPage />} />

      {import.meta.env.DEV ? <Route path="/_componentes" element={<PaginaComponentes />} /> : null}

      {usuario ? (
        <>
          <Route path="/" element={<Navigate to={rutaInicio} replace />} />
          <Route
            path="/cuenta"
            element={
              <MiCuentaPage
                sesion={sesionTexto}
                rolBase={rolBase}
                menu={menu}
                rutaActual="/cuenta"
                alSalir={alSalir}
                tema={tema}
                alCambiarTema={alCambiarTema}
                usuarioSesion={usuario}
              />
            }
          />
          <Route
            path="/cuenta/cambiar-contrasena"
            element={
              <MiCuentaPage
                sesion={sesionTexto}
                rolBase={rolBase}
                menu={menu}
                rutaActual="/cuenta/cambiar-contrasena"
                alSalir={alSalir}
                tema={tema}
                alCambiarTema={alCambiarTema}
                usuarioSesion={usuario}
              />
            }
          />
          <Route
            path="/admin/inicio"
            element={
              rolBase === 'admin_ti' ? (
                <InicioAdminPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  rutaActual="/admin/inicio"
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              ) : (
                <NoEncontrado rutaInicio={rutaInicio} />
              )
            }
          />
          <Route
            path="/admin/usuarios"
            element={
              puede('usuarios.administrar') || puede('usuarios.crear_de_su_rol') ? (
                <UsuariosPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  rutaActual="/admin/usuarios"
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              ) : (
                <SinPermiso rutaInicio={rutaInicio} />
              )
            }
          />
          <Route
            path="/admin/usuarios/nuevo"
            element={
              puede('usuarios.administrar') || puede('usuarios.crear_de_su_rol') ? (
                <DetalleEditarUsuarioPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  rutaActual="/admin/usuarios"
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                  usuarioSesion={usuario}
                  esNuevo
                />
              ) : (
                <SinPermiso rutaInicio={rutaInicio} />
              )
            }
          />
          <Route
            path="/admin/usuarios/:id"
            element={
              puede('usuarios.administrar') || puede('usuarios.crear_de_su_rol') ? (
                <DetalleEditarUsuarioPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  rutaActual="/admin/usuarios"
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                  usuarioSesion={usuario}
                />
              ) : (
                <SinPermiso rutaInicio={rutaInicio} />
              )
            }
          />
          <Route
            path="/admin/roles"
            element={
              <ConPermiso
                codigo="roles.consultar"
                alternativa={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <RolesPermisosPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  rutaActual="/admin/roles"
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          <Route
            path="/admin/roles/:id"
            element={
              <ConPermiso
                codigo="roles.consultar"
                alternativa={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <RolesPermisosPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  rutaActual="/admin/roles"
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          <Route
            path="/admin/historiales/usuarios"
            element={
              <ConPermiso
                codigo="usuarios.administrar"
                alternativa={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <HistorialUsuariosPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  rutaActual="/admin/historiales/usuarios"
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          {/* P2 · Parámetros del contrato (hotelería) y Reglas de franjas (Nutrición) */}
          <Route
            path="/hoteleria/parametros"
            element={
              rolBase === 'hoteleria' ? (
                <ParametrosPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  rutaActual="/hoteleria/parametros"
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              ) : (
                <SinPermiso rutaInicio={rutaInicio} />
              )
            }
          />
          <Route
            path="/hoteleria/parametros/menu/:id"
            element={
              <ConPermiso
                codigo="parametros.editar"
                alternativa={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <NuevaEditarMenuPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          <Route
            path="/hoteleria/parametros/incremento"
            element={
              <ConPermiso
                codigo="parametros.editar"
                alternativa={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <IncrementoPreciosPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          <Route
            path="/hoteleria/parametros/contrato/nuevo"
            element={
              <ConPermiso
                codigo="parametros.editar"
                alternativa={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <NuevoContratoPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          <Route
            path="/nutricion/configuracion"
            element={
              puede('franjas.reglas_editar') || puede('configuracion.editar_nutricion') ? (
                <ReglasFranjasPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              ) : (
                <SinPermiso rutaInicio={rutaInicio} />
              )
            }
          />
          <Route
            path="/nutricion/configuracion/reglas-franjas"
            element={
              puede('franjas.reglas_editar') || puede('configuracion.editar_nutricion') ? (
                <ReglasFranjasPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              ) : (
                <SinPermiso rutaInicio={rutaInicio} />
              )
            }
          />
          {/* P6 · Convenios de médicos (cargar Excel, nuevo y detalle) */}
          <Route
            path="/docencia/convenios/cargar"
            element={
              <ConPermiso
                codigo="convenios.cargar"
                alternativa={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <CargarExcelConveniosPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          <Route
            path="/docencia/convenios/nuevo"
            element={
              <ConPermiso
                codigo="convenios.editar"
                alternativa={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <DetalleEditarConvenioPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                  esNuevo
                />
              </ConPermiso>
            }
          />
          <Route
            path="/docencia/convenios/:id"
            element={
              rolBase === 'docencia' ? (
                <DetalleEditarConvenioPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              ) : (
                <SinPermiso rutaInicio={rutaInicio} />
              )
            }
          />
          <Route
            path="/hoteleria/medicos/convenios/:id"
            element={
              rolBase === 'hoteleria' ? (
                <DetalleEditarConvenioPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                  soloLectura
                />
              ) : (
                <SinPermiso rutaInicio={rutaInicio} />
              )
            }
          />
          <Route
            path="/hoteleria/medicos/comidas/nueva"
            element={
              <ConPermiso
                codigo="comidas_medicos.registrar"
                respaldo={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <RegistrarComidaMedicoPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          <Route
            path="/hoteleria/medicos/comidas/:id"
            element={
              <ConPermiso
                codigo="comidas_medicos.registrar"
                respaldo={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <DetalleEditarComidaMedicoPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          <Route
            path="/hoteleria/medicos/:id/comidas"
            element={
              <ConPermiso
                codigo="comidas_medicos.registrar"
                respaldo={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <ComidasDelMedicoPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          <Route
            path="/docencia/medicos/:id/comidas"
            element={
              <ConPermiso
                codigo="convenios.cargar"
                respaldo={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <ComidasDelMedicoPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          {/* P9 · Cierre, novedades y ajustes */}
          <Route
            path="/hoteleria/historiales/ajustes"
            element={
              rolBase === 'hoteleria' ? (
                <HistorialAjustesPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              ) : (
                <SinPermiso rutaInicio={rutaInicio} />
              )
            }
          />
          <Route
            path="/hoteleria/ajustes/nuevo"
            element={
              <ConPermiso
                codigo="ajustes.registrar"
                alternativa={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <NuevoAjustePage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          <Route
            path="/hoteleria/ajustes/:id"
            element={
              rolBase === 'hoteleria' ? (
                <DetalleAjustePage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              ) : (
                <SinPermiso rutaInicio={rutaInicio} />
              )
            }
          />
          <Route
            path="/hoteleria/periodos/:id"
            element={
              rolBase === 'hoteleria' ? (
                <DetallePeriodoPage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              ) : (
                <SinPermiso rutaInicio={rutaInicio} />
              )
            }
          />
          <Route
            path="/hoteleria/periodos/:id/aprobar"
            element={
              <ConPermiso
                codigo="periodos.aprobar"
                alternativa={<SinPermiso rutaInicio={rutaInicio} />}
              >
                <AprobacionCierrePage
                  sesion={sesionTexto}
                  rolBase={rolBase}
                  menu={menu}
                  alSalir={alSalir}
                  tema={tema}
                  alCambiarTema={alCambiarTema}
                />
              </ConPermiso>
            }
          />
          {['hoteleria', 'nutricion', 'enfermeria', 'contratista', 'docencia'].map((rol) => (
            <Route
              key={`nov-${rol}`}
              path={`/${rol}/novedades`}
              element={
                rolBase === rol ? (
                  <BandejaNovedadesPage
                    sesion={sesionTexto}
                    rolBase={rolBase}
                    menu={menu}
                    alSalir={alSalir}
                    tema={tema}
                    alCambiarTema={alCambiarTema}
                  />
                ) : (
                  <SinPermiso rutaInicio={rutaInicio} />
                )
              }
            />
          ))}
          {['hoteleria', 'nutricion', 'enfermeria', 'contratista', 'docencia'].map((rol) => (
            <Route
              key={`novd-${rol}`}
              path={`/${rol}/novedades/:id`}
              element={
                rolBase === rol ? (
                  <DetalleResolverNovedadPage
                    sesion={sesionTexto}
                    rolBase={rolBase}
                    menu={menu}
                    alSalir={alSalir}
                    tema={tema}
                    alCambiarTema={alCambiarTema}
                  />
                ) : (
                  <SinPermiso rutaInicio={rutaInicio} />
                )
              }
            />
          ))}
          {rutasRol
            .filter((r) => r.paquete !== 'P1' && r.paquete !== 'P2')
            .map((r) => {
              const Vista = VISTAS_POR_RUTA[r.ruta];
              const propsPantalla = {
                sesion: sesionTexto,
                rolBase,
                menu,
                rutaActual: r.rutaMenu ?? r.ruta,
                titulo: r.titulo,
                horario: r.horario,
                alSalir,
                tema,
                alCambiarTema,
              };
              return (
                <Route
                  key={r.ruta}
                  path={r.ruta}
                  element={
                    r.permiso && !puede(r.permiso) ? (
                      <SinPermiso rutaInicio={rutaInicio} />
                    ) : Vista ? (
                      <Vista propsPantalla={propsPantalla} />
                    ) : (
                      <PaginaProvisional {...propsPantalla} paquete={r.paquete} />
                    )
                  }
                />
              );
            })}
        </>
      ) : null}

      <Route path="*" element={<NoEncontrado rutaInicio={rutaInicio} />} />
    </Routes>
  );
}
