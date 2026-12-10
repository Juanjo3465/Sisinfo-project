import { useId, useMemo, useRef, useState } from 'react';
import { Pantalla } from '../../components/layout/index.js';
import { erroresDeCampo } from '../../api/ayudas.js';
import { Aviso, Vacio, useEstadoDeConsulta } from '../../components/ui/index.js';
import { formatearFechaLarga } from '../../formato.js';
import { guardarFiltrosVista, leerPreferencias } from '../../preferencias.js';
import { Campana } from '../inicio/index.js';
import { filtrosDeReporte, useFranjasReporte, useReporte } from './api.js';
import { BotonExportar } from './BotonExportar.jsx';
import { FiltrosReporte } from './FiltrosReporte.jsx';
import {
  AvisoFuentesPendientes,
  PanelConsumo,
  PanelDesempeno,
  PanelPresupuesto,
} from './PanelesReporte.jsx';
import { consumoVacio, desempenoVacio, presupuestoVacio } from './reglasReporte.js';
import estilos from './Reportes.module.css';

const VISTA_REPORTES = 'reportes';
const TITULO = 'Reportes';

const PESTANAS = [
  { id: 'desempeno', texto: 'Desempeño', vacio: desempenoVacio, Panel: PanelDesempeno },
  { id: 'consumo', texto: 'Consumo', vacio: consumoVacio, Panel: PanelConsumo },
  { id: 'presupuesto', texto: 'Presupuesto', vacio: presupuestoVacio, Panel: PanelPresupuesto },
];

function leerGuardado() {
  const guardado = leerPreferencias().filtrosPorVista?.[VISTA_REPORTES] ?? {};
  return {
    pestana: PESTANAS.some((p) => p.id === guardado.pestana) ? guardado.pestana : 'desempeno',
    filtros: guardado.filtros ?? null,
  };
}

function Pestanas({ activa, alCambiar, idBase }) {
  const refs = useRef({});
  const mover = (evento, indice) => {
    const paso = { ArrowRight: 1, ArrowLeft: -1 }[evento.key];
    let destino = null;
    if (paso) destino = (indice + paso + PESTANAS.length) % PESTANAS.length;
    if (evento.key === 'Home') destino = 0;
    if (evento.key === 'End') destino = PESTANAS.length - 1;
    if (destino === null) return;
    evento.preventDefault();
    alCambiar(PESTANAS[destino].id);
    refs.current[PESTANAS[destino].id]?.focus();
  };
  return (
    <div role="tablist" aria-label="Tipo de reporte" className={estilos.pestanas}>
      {PESTANAS.map((p, i) => (
        <button
          key={p.id}
          ref={(el) => {
            refs.current[p.id] = el;
          }}
          type="button"
          role="tab"
          id={`${idBase}-pestana-${p.id}`}
          aria-selected={activa === p.id}
          aria-controls={`${idBase}-panel-${p.id}`}
          tabIndex={activa === p.id ? 0 : -1}
          onClick={() => alCambiar(p.id)}
          onKeyDown={(e) => mover(e, i)}
          className={`${estilos.pestana} ${activa === p.id ? estilos.pestanaActiva : ''} texto-etiqueta`.trim()}
        >
          {p.texto}
        </button>
      ))}
    </div>
  );
}

function ContenidoReporte({ pestana, filtros }) {
  const consulta = useReporte(pestana.id, filtros);
  const franjas = useFranjasReporte();
  const nombresFranja = useMemo(() => {
    const lista = franjas.data?.elementos ?? (Array.isArray(franjas.data) ? franjas.data : []);
    return new Map(lista.map((f) => [f.id, f.nombre]));
  }, [franjas.data]);
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: pestana.vacio,
    mensajeCargando: `Calculando el reporte de ${pestana.texto.toLowerCase()}…`,
    tituloVacio: 'Sin datos en este periodo',
    detalleVacio: 'No hay registros para el periodo o rango elegido.',
    tituloNoEncontrado: 'Periodo no encontrado',
    detalleNoEncontrado: 'El periodo elegido no existe. Elige otro.',
  });
  const datos = consulta.data;
  const { Panel } = pestana;
  if (consulta.error?.estado === 400) {
    // Rango o filtro rechazado por el servidor (p. ej. 400 `rango_invalido`).
    const { campos, resumen } = erroresDeCampo(consulta.error);
    return (
      <Aviso tipo="Error" titulo="No se pudo calcular el reporte" detalle={resumen}>
        {Object.values(campos).length ? (
          <ul className={estilos.listaErrores}>
            {Object.entries(campos).map(([campo, mensaje]) => (
              <li key={campo} className="texto-secundario">
                {mensaje}
              </li>
            ))}
          </ul>
        ) : null}
      </Aviso>
    );
  }
  return (
    <>
      {datos ? (
        <p className={`${estilos.cabeceraReporte} texto-secundario`}>
          {`Del ${formatearFechaLarga(datos.desde)} al ${formatearFechaLarga(datos.hasta)} · ${datos.dias} días`}
        </p>
      ) : null}
      {datos ? <AvisoFuentesPendientes fuentes={datos.fuentes_pendientes} /> : null}
      {estado.listo ? <Panel datos={datos} franjas={nombresFranja} /> : estado.elemento}
    </>
  );
}

/**
 * Reportes de Hotelería [API 14], ficha `docs/prototipo/p11/reportes.md`: pestañas
 * Desempeño, Consumo y Presupuesto con el mismo filtro (periodo o rango). Vacío al
 * inicio hasta elegir un filtro; el filtro y la pestaña se recuerdan [preferencias].
 * Solo Desempeño tiene exportación en [API 14].
 */
export function ReportesPage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;
  const idBase = useId();
  const [{ pestana: inicialPestana, filtros: inicialFiltros }] = useState(leerGuardado);
  const [pestana, setPestana] = useState(inicialPestana);
  const [seleccion, setSeleccion] = useState(inicialFiltros);
  const filtros = filtrosDeReporte(seleccion ?? {});
  const activa = PESTANAS.find((p) => p.id === pestana);

  const guardar = (siguientePestana, siguientesFiltros) =>
    guardarFiltrosVista(VISTA_REPORTES, { pestana: siguientePestana, filtros: siguientesFiltros });

  const cambiarPestana = (id) => {
    setPestana(id);
    guardar(id, seleccion);
  };
  const aplicar = (nuevos) => {
    setSeleccion(nuevos);
    guardar(pestana, nuevos);
  };

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual ?? '/hoteleria/reportes'}
      horario="NoAplica"
      titulo={TITULO}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <FiltrosReporte inicial={inicialFiltros} alAplicar={aplicar} />
      <Pestanas activa={pestana} alCambiar={cambiarPestana} idBase={idBase} />
      <section
        role="tabpanel"
        id={`${idBase}-panel-${activa.id}`}
        aria-labelledby={`${idBase}-pestana-${activa.id}`}
        className={estilos.contenidoPestana}
      >
        {activa.id === 'desempeno' ? (
          <div className={estilos.barraAcciones}>
            <BotonExportar
              ruta="/reportes/desempeno/exportar"
              filtros={filtros}
              nombreArchivo="reporte-desempeno"
            />
          </div>
        ) : null}
        {filtros ? (
          <ContenidoReporte key={activa.id} pestana={activa} filtros={filtros} />
        ) : (
          <Vacio
            titulo="Elige un periodo o un rango"
            detalle="El reporte aparece aquí cuando eliges qué consultar."
          />
        )}
      </section>
    </Pantalla>
  );
}
