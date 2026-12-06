import { useEffect } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router';
import { api, EVENTO_NO_AUTORIZADO } from '../api/cliente.js';
import { CLAVE_SESION, useSesion } from '../api/sesion.jsx';
import { Cargando, ErrorDeCarga } from '../components/ui/EstadosComunes/EstadosComunes.jsx';
import { useTema } from '../ContextoTema.jsx';
import { obtenerMenuRol } from './menus.js';
import { PaginaComponentes } from './PaginaComponentes.jsx';
import { PaginaProvisional } from './PaginaProvisional.jsx';
import { NoEncontrado, SinPermiso } from './PaginasEstadoRuta.jsx';
import { RUTAS_POR_ROL } from './rutasPorRol.js';
import { VISTAS_POR_RUTA } from './vistas.js';
import estilos from './Rutas.module.css';

function PantallaAccesoProvisional({ titulo }) {
  return (
    <main className={estilos.contenedor}>
      <h1 className="texto-display-l">{titulo}</h1>
      <p className="texto-cuerpo">Esta pantalla la construye P1.</p>
    </main>
  );
}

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
    ubicacion.pathname !== '/_componentes'
  ) {
    return <Navigate to="/cuenta" replace />;
  }

  return (
    <Routes>
      <Route path="/ingreso" element={<PantallaAccesoProvisional titulo="Ingreso al SGDA" />} />
      <Route
        path="/recuperar-contrasena"
        element={<PantallaAccesoProvisional titulo="Recuperar contraseña" />}
      />
      <Route
        path="/restablecer-contrasena"
        element={<PantallaAccesoProvisional titulo="Restablecer contraseña" />}
      />

      {import.meta.env.DEV ? <Route path="/_componentes" element={<PaginaComponentes />} /> : null}

      {usuario ? (
        <>
          <Route path="/" element={<Navigate to={rutaInicio} replace />} />
          <Route
            path="/cuenta"
            element={
              <PaginaProvisional
                sesion={sesionTexto}
                rolBase={usuario.rol_base}
                menu={menu}
                rutaActual="/cuenta"
                titulo="Mi cuenta"
                paquete="P1"
                alSalir={alSalir}
                tema={tema}
                alCambiarTema={alCambiarTema}
              />
            }
          />
          {rutasRol.map((r) => {
            const Vista = VISTAS_POR_RUTA[r.ruta];
            const propsPantalla = {
              sesion: sesionTexto,
              rolBase: usuario.rol_base,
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
