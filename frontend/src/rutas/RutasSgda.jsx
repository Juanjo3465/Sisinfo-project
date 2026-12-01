import { useEffect } from 'react';
import { Navigate, Route, Routes, useLocation, useNavigate } from 'react-router';
import { EVENTO_NO_AUTORIZADO } from '../api/cliente.js';
import { useSesion } from '../api/sesion.jsx';
import { obtenerMenuRol } from './menus.js';
import { PaginaComponentes } from './PaginaComponentes.jsx';
import { PaginaProvisional } from './PaginaProvisional.jsx';
import { NoEncontrado, SinPermiso } from './PaginasEstadoRuta.jsx';
import { RUTAS_POR_ROL } from './rutasPorRol.js';

function PantallaAccesoProvisional({ titulo }) {
  return (
    <main style={{ padding: 'var(--espacio-24)' }}>
      <h1 className="texto-display-l">{titulo}</h1>
      <p className="texto-cuerpo">Esta pantalla la construye P1.</p>
    </main>
  );
}

export function RutasSgda({ tema, alCambiarTema }) {
  const navegar = useNavigate();
  const ubicacion = useLocation();
  const { usuario, isLoading, puede } = useSesion();

  useEffect(() => {
    const manejar401 = (e) => {
      const volver = encodeURIComponent(e.detail?.volver ?? '/');
      navegar(`/ingreso?volver=${volver}`, { replace: true });
    };
    window.addEventListener(EVENTO_NO_AUTORIZADO, manejar401);
    return () => window.removeEventListener(EVENTO_NO_AUTORIZADO, manejar401);
  }, [navegar]);

  const esRutaPublica = ['/ingreso', '/recuperar-contrasena', '/restablecer-contrasena'].includes(
    ubicacion.pathname
  );

  if (isLoading && !esRutaPublica && ubicacion.pathname !== '/_componentes') {
    return (
      <main style={{ padding: 'var(--espacio-24)' }} role="status" aria-live="polite">
        <p className="texto-cuerpo">Cargando sesión…</p>
      </main>
    );
  }

  const menu = usuario ? obtenerMenuRol(usuario.rol_base, puede) : null;
  const sesionTexto = usuario ? `${menu.nombreRol} · ${usuario.nombre}` : '';
  const rutaInicio = usuario?.pantalla_inicio ?? menu?.inicio ?? '/ingreso';
  const rutasRol = usuario ? (RUTAS_POR_ROL[usuario.rol_base] ?? []) : [];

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
                tema={tema}
                alCambiarTema={alCambiarTema}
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
