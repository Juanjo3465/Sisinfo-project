import { useRef, useState } from 'react';
import { Boton, CampoTexto, Chip, GrupoChipsFiltro, Selector } from '../../components/ui/index.js';
import { formatearFechaCorta } from '../../formato.js';
import { usePeriodosReporte } from './api.js';
import { TOPE_DIAS_RANGO, validarRango } from './reglasReporte.js';
import estilos from './Reportes.module.css';

function etiquetaPeriodo(p) {
  return `${p.nombre} · ${formatearFechaCorta(p.desde)} a ${formatearFechaCorta(p.hasta)}`;
}

/**
 * Periodo **o** rango de fechas para los tres reportes. `inicial` viene de las
 * preferencias; `alAplicar` recibe `{ modo, periodoId, desde, hasta }` ya válido.
 * `erroresServidor` son los `campos` de un 400 del servidor.
 */
export function FiltrosReporte({ inicial, alAplicar, erroresServidor = {} }) {
  const periodos = usePeriodosReporte();
  const [modo, setModo] = useState(inicial?.modo ?? 'periodo');
  const [periodoId, setPeriodoId] = useState(inicial?.periodoId ?? '');
  const [desde, setDesde] = useState(inicial?.desde ?? '');
  const [hasta, setHasta] = useState(inicial?.hasta ?? '');
  const [errores, setErrores] = useState({});
  const refPeriodo = useRef(null);
  const refDesde = useRef(null);
  const refHasta = useRef(null);

  const lista = periodos.data?.elementos ?? (Array.isArray(periodos.data) ? periodos.data : []);
  const mensajes = { ...erroresServidor, ...errores };

  const aplicar = (evento) => {
    evento.preventDefault();
    const nuevos =
      modo === 'periodo'
        ? periodoId
          ? {}
          : { periodo_id: 'Elige un periodo.' }
        : validarRango(desde, hasta);
    setErrores(nuevos);
    const primero = Object.keys(nuevos)[0];
    if (primero) {
      const refs = { periodo_id: refPeriodo, desde: refDesde, hasta: refHasta };
      refs[primero]?.current?.focus();
      return;
    }
    alAplicar({ modo, periodoId: modo === 'periodo' ? periodoId : '', desde, hasta });
  };

  const cambiarModo = (nuevo) => {
    setModo(nuevo);
    setErrores({});
  };

  return (
    <form
      className={estilos.filtros}
      onSubmit={aplicar}
      noValidate
      aria-label="Filtros del reporte"
    >
      <GrupoChipsFiltro etiqueta="Consultar por">
        <Chip
          esRadio
          texto="Periodo"
          seleccionado={modo === 'periodo'}
          alHacerClic={() => cambiarModo('periodo')}
        />
        <Chip
          esRadio
          texto="Rango de fechas"
          seleccionado={modo === 'rango'}
          alHacerClic={() => cambiarModo('rango')}
        />
      </GrupoChipsFiltro>
      {modo === 'periodo' ? (
        <Selector
          ref={refPeriodo}
          etiqueta="Periodo"
          valor={String(periodoId)}
          alCambiar={setPeriodoId}
          placeholder={periodos.isPending ? 'Cargando periodos…' : 'Elige un periodo'}
          opciones={lista.map((p) => ({ valor: String(p.id), etiqueta: etiquetaPeriodo(p) }))}
          mensajeError={mensajes.periodo_id}
          ayuda={periodos.isError ? 'No se pudieron cargar los periodos; usa un rango.' : undefined}
        />
      ) : (
        <>
          <CampoTexto
            ref={refDesde}
            etiqueta="Desde"
            tipo="date"
            valor={desde}
            alCambiar={setDesde}
            mensajeError={mensajes.desde}
          />
          <CampoTexto
            ref={refHasta}
            etiqueta="Hasta"
            tipo="date"
            valor={hasta}
            alCambiar={setHasta}
            mensajeError={mensajes.hasta}
            ayuda={`Hasta ${TOPE_DIAS_RANGO} días.`}
          />
        </>
      )}
      <Boton type="submit" texto="Ver reporte" />
    </form>
  );
}
