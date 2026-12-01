import { obtenerAyudaRol } from '../../../ayuda/index.js';
import { AccionEnLinea } from '../../ui/AccionEnLinea/AccionEnLinea.jsx';
import { EstadoComida } from '../../ui/EstadoComida/EstadoComida.jsx';
import { PanelDeslizante } from '../../ui/PanelDeslizante/PanelDeslizante.jsx';
import { Seccion } from '../../ui/Seccion/Seccion.jsx';
import estilos from './PanelAyuda.module.css';

export function PanelAyuda({ abierto, rolBase = 'nutricion', rutaActual = '', alCerrar }) {
  const { guias, mostrarEstados } = obtenerAyudaRol(rolBase, rutaActual);

  return (
    <PanelDeslizante abierto={abierto} titulo="Ayuda" alCerrar={alCerrar}>
      <div className={estilos.contenido}>
        <Seccion titulo="Guías de tus tareas">
          <div className={estilos.guias}>
            {guias.map((g) => (
              <article key={g.id} className={estilos.guia}>
                <h3 className={`${estilos.guiaTitulo} texto-cuerpo-fuerte`}>{g.titulo}</h3>
                <ol className={estilos.pasos}>
                  {g.pasos.map((p) => (
                    <li key={p} className="texto-secundario">
                      {p}
                    </li>
                  ))}
                </ol>
                {g.destino ? (
                  <AccionEnLinea
                    texto={`Ir a ${g.titulo.toLowerCase()}`}
                    a={g.destino}
                    alHacerClic={alCerrar}
                  />
                ) : null}
              </article>
            ))}
          </div>
        </Seccion>

        {mostrarEstados ? (
          <Seccion titulo="Qué significa cada estado">
            <div className={estilos.estados}>
              <EstadoComida estado="Programada" />
              <EstadoComida estado="Enviada" />
              <EstadoComida estado="Consumida" />
              <EstadoComida estado="Novedad" />
              <EstadoComida estado="Cambio" />
            </div>
          </Seccion>
        ) : null}

        <Seccion titulo="Atajos de teclado">
          <p className={`${estilos.soporte} texto-secundario`}>
            Buscar · <strong>/</strong> · Navegar filas · <strong>↑ ↓</strong> · Abrir detalle ·{' '}
            <strong>Enter</strong> · Cerrar · <strong>Esc</strong>
          </p>
        </Seccion>

        <Seccion titulo="Soporte">
          <p className={`${estilos.soporte} texto-cuerpo`}>
            Mesa de ayuda TI · extensión 2200 · lunes a viernes, 7:00 a 17:00.
          </p>
        </Seccion>
      </div>
    </PanelDeslizante>
  );
}
