import { useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router';
import { api, EVENTO_NO_AUTORIZADO } from '../api/cliente.js';
import { CLAVE_SESION, useSesion } from '../api/sesion.jsx';
import { Cargando, ErrorDeCarga } from '../components/ui/EstadosComunes/EstadosComunes.jsx';
import { useTema } from '../ContextoTema.jsx';
import {
  IngresoPage,
  MiCuentaPage,
  RecuperarContrasenaPage,
  RestablecerContrasenaPage,
} from '../features/acceso/index.js';
import { obtenerMenuRol } from './menus.js';
import { PaginaComponentes } from './PaginaComponentes.jsx';
import { PaginaProvisional } from './PaginaProvisional.jsx';
import { NoEncontrado, SinPermiso } from './PaginasEstadoRuta.jsx';
import { RUTAS_POR_ROL } from './rutasPorRol.js';
import estilos from './Rutas.module.css';

export function RutasSgda({ tema: temaProp, alCambiarTema: alCambiarTemaProp } = {}) {
  const { tema: temaCtx, alternarTema } = useTema();
  const tema = temaProp ?? temaCtx;
  const alCambiarTema = alCambiarTemaProp ?? alternarTema;
  const navegar = useNavigate();
  const ubicacion = useLocation();
  const qc = useQueryClient();
  const { usuario, isLoading, isError, error, errorUpdatedAt, refetch, puede } = useSesion();

  useEffect(() => {
    const manejar401 = (e) => {
      const volver = encodeURIComponent(e.detail?.volver ?? '/');
      navegar(`/ingreso?volver=${volver}`, { replace: true });
    };
    window.addEventListener(EVENTO_NO_AUTORIZADO, manejar401);
    return () => window.removeEventListener(EVENTO_NO_AUTORIZADO, manejar401);
  }, [navegar]);

  const alSalir = async () => {
    try {
      await api('/auth/logout', { metodo: 'POST' });
    } catch {
      // Si la sesión ya expiró en el servidor, igual limpiamos el estado local
    }
    qc.removeQueries({ queryKey: CLAVE_SESION });
    navegar('/ingreso', { replace: true });
  };

  const esRutaPublica = ['/ingreso', '/recuperar-contrasena', '/restablecer-contrasena'].includes(
    ubicacion.pathname
  );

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
          {rutasRol.map((r) => (
            <Route
              key={r.ruta}
              path={r.ruta}
              element={
                r.permiso && !puede(r.permiso) ? (
                  <SinPermiso rutaInicio={rutaInicio} />
                ) : (
                  <PaginaProvisional
                    sesion={sesionTexto}
                    rolBase={usuario.rol_base}
                    menu={menu}
                    rutaActual={r.ruta}
                    titulo={r.titulo}
                    paquete={r.paquete}
                    horario={r.horario}
                    alSalir={alSalir}
                    tema={tema}
                    alCambiarTema={alCambiarTema}
                  />
                )
              }
            />
          ))}
        </>
      ) : null}

      <Route path="*" element={<NoEncontrado rutaInicio={rutaInicio} />} />
    </Routes>
  );
}
