import { useState } from 'react';
import { Link } from 'react-router';
import { api } from '../../api/cliente.js';
import { Aviso, Boton, CampoTexto } from '../../components/ui/index.js';
import estilos from './Acceso.module.css';

export function RecuperarContrasenaPage() {
  const [correoOUsuario, setCorreoOUsuario] = useState('');
  const [enviando, setEnviando] = useState(false);
  const [enviado, setEnviado] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const manejarEnvio = async (e) => {
    e.preventDefault();
    setErrorMsg('');
    if (!correoOUsuario.trim()) {
      setErrorMsg('Ingresa tu correo institucional o nombre de usuario.');
      return;
    }

    setEnviando(true);
    try {
      await api('/auth/recuperar-contrasena', {
        metodo: 'POST',
        cuerpo: { correo_o_usuario: correoOUsuario.trim() },
      });
      setEnviado(true);
    } catch (err) {
      setErrorMsg(err?.message || 'No se pudo enviar el enlace. Intenta de nuevo.');
    } finally {
      setEnviando(false);
    }
  };

  return (
    <main className={estilos.fondoPublico}>
      <section className={estilos.tarjetaPublica} aria-labelledby="titulo-recuperar">
        <Link to="/ingreso" className={estilos.enlaceSecundario}>
          ← Volver a Ingreso
        </Link>

        <header className={estilos.cabeceraMarca}>
          <h1 id="titulo-recuperar" className={`${estilos.tituloPublico} texto-display-l`}>
            {enviado ? 'Revisa tu correo' : 'Recuperar contraseña'}
          </h1>
        </header>

        {enviado ? (
          <div className={estilos.formulario}>
            <Aviso
              tipo="Info"
              titulo="Si la cuenta existe, enviamos un enlace al correo registrado."
              detalle="El enlace es válido por 30 minutos y solo se puede usar una vez."
            />
            <Link to="/ingreso" className={estilos.enlaceSecundario}>
              Volver a Ingreso
            </Link>
          </div>
        ) : (
          <form onSubmit={manejarEnvio} className={estilos.formulario} noValidate>
            {errorMsg ? <Aviso tipo="Error" titulo={errorMsg} /> : null}
            <CampoTexto
              etiqueta="Correo o usuario"
              nombre="correo_o_usuario"
              valor={correoOUsuario}
              alCambiar={setCorreoOUsuario}
              placeholder="Ej. npardo o npardo@homil.gov.co"
            />
            <div className={estilos.accionesFormulario}>
              <Boton
                type="submit"
                tipo="Primario"
                tamano="Grande"
                texto={enviando ? 'Enviando…' : 'Enviar enlace'}
                deshabilitado={enviando}
              />
            </div>
          </form>
        )}
      </section>
    </main>
  );
}
