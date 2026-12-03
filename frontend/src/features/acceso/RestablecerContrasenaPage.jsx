import { useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { api } from '../../api/cliente.js';
import { Aviso, Boton, CampoTexto } from '../../components/ui/index.js';
import { RequisitosContrasena } from './RequisitosContrasena.jsx';
import { cumplePoliticaContrasena } from './politicaContrasena.js';
import estilos from './Acceso.module.css';

export function RestablecerContrasenaPage() {
  const [params] = useSearchParams();
  const navegar = useNavigate();
  const token = params.get('token') ?? '';

  const [contrasenaNueva, setContrasenaNueva] = useState('');
  const [confirmacion, setConfirmacion] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [enlaceVencido, setEnlaceVencido] = useState(!token);
  const [errorMsg, setErrorMsg] = useState('');

  const manejarEnvio = async (e) => {
    e.preventDefault();
    setErrorMsg('');

    if (!cumplePoliticaContrasena(contrasenaNueva)) {
      setErrorMsg('La contraseña debe cumplir todos los requisitos indicados.');
      return;
    }
    if (contrasenaNueva !== confirmacion) {
      setErrorMsg('Las contraseñas no coinciden.');
      return;
    }

    setEnviando(true);
    try {
      await api('/auth/restablecer-contrasena', {
        metodo: 'POST',
        cuerpo: { token, contrasena_nueva: contrasenaNueva },
      });
      navegar('/ingreso', { replace: true, state: { avisoContrasenaActualizada: true } });
    } catch (err) {
      if (err?.codigo === 'enlace_vencido') {
        setEnlaceVencido(true);
      } else {
        setErrorMsg(err?.message || 'No se pudo guardar la contraseña.');
      }
    } finally {
      setEnviando(false);
    }
  };

  return (
    <main className={estilos.fondoPublico}>
      <section className={estilos.tarjetaPublica} aria-labelledby="titulo-restablecer">
        <header className={estilos.cabeceraMarca}>
          <h1 id="titulo-restablecer" className={`${estilos.tituloPublico} texto-display-l`}>
            {enlaceVencido ? 'Enlace vencido' : 'Crear nueva contraseña'}
          </h1>
        </header>

        {enlaceVencido ? (
          <div className={estilos.formulario}>
            <Aviso
              tipo="Error"
              titulo="El enlace de recuperación es inválido, ya fue usado o está vencido."
              detalle="Solicita un enlace nuevo desde la pantalla de recuperación."
            />
            <Link to="/recuperar-contrasena" className={estilos.enlaceSecundario}>
              Solicitar un enlace nuevo
            </Link>
            <Link to="/ingreso" className={estilos.enlaceSecundario}>
              ← Volver a Ingreso
            </Link>
          </div>
        ) : (
          <form onSubmit={manejarEnvio} className={estilos.formulario} noValidate>
            {errorMsg ? <Aviso tipo="Error" titulo={errorMsg} /> : null}
            <CampoTexto
              etiqueta="Nueva contraseña"
              nombre="contrasena_nueva"
              tipo="password"
              valor={contrasenaNueva}
              alCambiar={setContrasenaNueva}
              autoComplete="new-password"
            />
            <RequisitosContrasena clave={contrasenaNueva} />
            <CampoTexto
              etiqueta="Confirmar contraseña"
              nombre="confirmacion"
              tipo="password"
              valor={confirmacion}
              alCambiar={setConfirmacion}
              autoComplete="new-password"
            />
            <div className={estilos.accionesFormulario}>
              <Boton
                type="submit"
                tipo="Primario"
                tamano="Grande"
                texto={enviando ? 'Guardando…' : 'Guardar contraseña'}
                deshabilitado={enviando}
              />
            </div>
          </form>
        )}
      </section>
    </main>
  );
}
