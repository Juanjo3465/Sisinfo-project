import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router';
import { api } from '../../api/cliente.js';
import { CLAVE_SESION } from '../../api/sesion.jsx';
import { Aviso, Boton, CampoTexto } from '../../components/ui/index.js';
import estilos from './Acceso.module.css';

function rutaVolverSegura(volver) {
  if (!volver || typeof volver !== 'string') return null;
  if (!volver.startsWith('/') || volver.startsWith('//')) return null;
  if (volver.startsWith('/ingreso')) return null;
  return volver;
}

export function IngresoPage() {
  const navegar = useNavigate();
  const ubicacion = useLocation();
  const [params] = useSearchParams();
  const qc = useQueryClient();
  const avisoContrasenaActualizada = Boolean(ubicacion.state?.avisoContrasenaActualizada);

  const [usuario, setUsuario] = useState('');
  const [clave, setClave] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');
  const [errorTipo, setErrorTipo] = useState('Error');

  const manejarEnvio = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    if (!usuario.trim() || !clave) {
      setErrorTipo('Error');
      setErrorMsg('Ingresa tu usuario y contraseña.');
      return;
    }

    setEnviando(true);
    try {
      const resp = await api('/auth/login', {
        metodo: 'POST',
        cuerpo: { usuario: usuario.trim(), clave },
      });
      const me = await qc.fetchQuery({
        queryKey: CLAVE_SESION,
        queryFn: () => api('/auth/me'),
      });
      if (resp?.debe_cambiar_contrasena || me?.debe_cambiar_contrasena) {
        navegar('/cuenta/cambiar-contrasena', { replace: true });
        return;
      }
      const destino = rutaVolverSegura(params.get('volver')) ?? me?.pantalla_inicio ?? '/';
      navegar(destino, { replace: true });
    } catch (err) {
      if (err?.estado === 429) {
        setErrorTipo('Atencion');
        setErrorMsg('Demasiados intentos seguidos. Espera un minuto e intenta de nuevo.');
      } else if (err?.estado === 403) {
        setErrorTipo('Error');
        setErrorMsg(
          err.message || 'La cuenta está desactivada o fuera de su vigencia de acceso.'
        );
      } else if (err?.estado === 401) {
        setErrorTipo('Error');
        setErrorMsg('Usuario o contraseña incorrectos.');
      } else {
        setErrorTipo('Error');
        setErrorMsg(err?.message || 'Usuario o contraseña incorrectos.');
      }
    } finally {
      setEnviando(false);
    }
  };

  return (
    <main className={estilos.fondoPublico}>
      <section className={estilos.tarjetaPublica} aria-labelledby="titulo-ingreso">
        <header className={estilos.cabeceraMarca}>
          <p className={`${estilos.marca} texto-leyenda-fuerte`}>SGDA · Ingresar</p>
          <h1 id="titulo-ingreso" className={`${estilos.tituloPublico} texto-display-l`}>
            Ingreso al SGDA
          </h1>
        </header>

        {avisoContrasenaActualizada && !errorMsg ? (
          <Aviso tipo="Info" titulo="Contraseña actualizada. Ya puedes ingresar." />
        ) : null}
        {errorMsg ? <Aviso tipo={errorTipo} titulo={errorMsg} /> : null}

        <form onSubmit={manejarEnvio} className={estilos.formulario} noValidate>
          <CampoTexto
            etiqueta="Usuario"
            nombre="usuario"
            valor={usuario}
            alCambiar={setUsuario}
            autoComplete="username"
            placeholder="Ej. npardo"
          />
          <CampoTexto
            etiqueta="Contraseña"
            nombre="clave"
            tipo="password"
            valor={clave}
            alCambiar={setClave}
            autoComplete="current-password"
          />
          <div className={estilos.accionesFormulario}>
            <Boton
              type="submit"
              tipo="Primario"
              tamano="Grande"
              texto={enviando ? 'Ingresando…' : 'Ingresar'}
              deshabilitado={enviando}
            />
            <Link to="/recuperar-contrasena" className={estilos.enlaceSecundario}>
              ¿Olvidaste tu contraseña?
            </Link>
          </div>
        </form>
      </section>
    </main>
  );
}
