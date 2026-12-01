import { useState } from 'react';
import { Link } from 'react-router';
import { LineaDia } from '../LineaDia/LineaDia.jsx';
import estilos from './Pase.module.css';

export function Pase({
  sesion = 'SGDA',
  inicioRuta = '/',
  horario = 'NoAplica',
  franjas,
  alAbrirAyuda,
  alSalir,
  alCambiarTema,
  tema = 'claro',
  slotCampana,
}) {
  const [alternado, setAlternado] = useState(null);
  const horarioAbierto = alternado?.para === horario ? alternado.valor : horario === 'Visible';

  return (
    <header className={estilos.cabecera}>
      <div className={estilos.barra}>
        <div className={estilos.izquierda}>
          <Link to={inicioRuta} className={estilos.marcaEnlace} aria-label="Ir al inicio">
            <svg
              width="28"
              height="32"
              viewBox="0 0 28 32"
              fill="none"
              xmlns="http://www.w3.org/2000/svg"
              aria-hidden="true"
            >
              <path
                d="M14 1.5L26 5.8V15.4C26 22.9 20.9 28.4 14 30.5C7.1 28.4 2 22.9 2 15.4V5.8L14 1.5Z"
                fill="var(--navegacion-fondo)"
                stroke="var(--navegacion-indicador)"
                strokeWidth="2"
              />
              <path
                d="M14 7.5V22.5M8.5 14H19.5"
                stroke="var(--navegacion-texto-activo)"
                strokeWidth="2.4"
                strokeLinecap="round"
              />
            </svg>
            <span className={`${estilos.marca} texto-marca`}>SGDA</span>
          </Link>
          <span className={`${estilos.sesion} texto-secundario`}>{sesion}</span>
        </div>

        <div className={estilos.derecha}>
          {horario !== 'NoAplica' ? (
            <button
              type="button"
              onClick={() => setAlternado({ para: horario, valor: !horarioAbierto })}
              aria-expanded={horarioAbierto}
              className={`${estilos.enlace} texto-secundario-fuerte`}
            >
              {horarioAbierto ? 'Ocultar horario' : 'Ver horario del día'}
            </button>
          ) : null}

          {slotCampana}

          {alCambiarTema ? (
            <button
              type="button"
              onClick={alCambiarTema}
              className={`${estilos.enlace} ${estilos.soloEscritorio} texto-secundario`}
            >
              {tema === 'oscuro' ? 'Modo claro' : 'Modo oscuro'}
            </button>
          ) : null}

          <button
            type="button"
            onClick={alAbrirAyuda}
            className={`${estilos.enlace} ${estilos.soloEscritorio} texto-secundario`}
          >
            Ayuda
          </button>

          <Link
            to="/cuenta"
            className={`${estilos.enlace} ${estilos.soloEscritorio} texto-secundario`}
          >
            Mi cuenta
          </Link>

          <button
            type="button"
            onClick={alSalir}
            className={`${estilos.enlace} ${estilos.soloEscritorio} texto-secundario`}
          >
            Salir
          </button>
        </div>
      </div>

      {horario !== 'NoAplica' && horarioAbierto ? <LineaDia franjas={franjas} /> : null}
    </header>
  );
}
