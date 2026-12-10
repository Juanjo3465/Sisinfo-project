// Detalle y rango de liquidación (P10, T5) [PROTO p10/detalle-liquidacion.md], [API 13].
// Dos rutas comparten las tarjetas, el aviso de pendientes, la tabla de servicios-prestados
// y la descarga 202 de las plantillas `factura` y `matriz`.
import { useEffect, useMemo, useRef, useState } from 'react';
import { useMatch, useParams } from 'react-router';
import { api, apiDescargar } from '../../api/cliente.js';
import { useTrabajo } from '../../api/ayudas.js';
import { Pantalla } from '../../components/layout/index.js';
import {
  ActualizadoA,
  Aviso,
  Boton,
  CampoTexto,
  Chip,
  Seccion,
  Selector,
  Tabla,
  TarjetaIndicador,
  useEstadoDeConsulta,
  useNotificaciones,
} from '../../components/ui/index.js';
import { formatearFechaCorta, formatearFechaLarga, formatearPesos } from '../../formato.js';
import {
  guardarFiltrosVista,
  leerPreferencias,
  restablecerFiltrosVista,
} from '../../preferencias.js';
import { Campana } from '../inicio/index.js';
import {
  CONCEPTOS,
  DIMENSIONES,
  etiquetaConcepto,
  etiquetaDimension,
  OPCIONES_LIQUIDABLE,
  construirConsulta,
  rangoPorDefecto,
  SOLICITANTES,
  useLiquidacionPeriodo,
  useLiquidacionRango,
  useServiciosPrestados,
} from './api.js';
import estilos from './Liquidacion.module.css';

const TAMANO_TABLA = 25;
const VISTA_RANGO = 'hoteleria-liquidacion-rango';
const VISTA_PERIODO = 'hoteleria-liquidacion-periodo';

const MOTIVOS_NO_LIQUIDABLE = {
  no_elaborada: 'No elaborada',
  no_entregada: 'No entregada',
  no_entregada_pendiente: 'No entregada (pendiente)',
  no_enviada: 'No enviada',
  sin_marcacion: 'Sin marcación',
  sin_convenio: 'Sin convenio',
  sobre_limite: 'Sobre el límite',
  fuera_de_fecha: 'Fuera de fecha',
};

function etiquetaNoLiquidable(motivo) {
  return MOTIVOS_NO_LIQUIDABLE[motivo] ?? motivo ?? 'No liquidable';
}

// --- Descarga de la exportación (202 + trabajo) ---------------------------------

function useDescargaExportacion() {
  const { notificar } = useNotificaciones();
  const [trabajoId, setTrabajoId] = useState(null);
  const [solicitando, setSolicitando] = useState(false);
  const descargadoRef = useRef(null);
  const trabajo = useTrabajo(trabajoId);

  useEffect(() => {
    const datos = trabajo.data;
    if (!datos || descargadoRef.current === datos.id) return;
    if (datos.estado === 'fallido') {
      descargadoRef.current = datos.id;
      notificar({ mensaje: 'No se pudo generar el archivo de liquidación.' });
      return;
    }
    if (datos.estado !== 'terminado') return;
    const archivoId = datos.resultado?.archivo_id;
    if (!archivoId) return;
    descargadoRef.current = datos.id;
    apiDescargar(`/archivos/${archivoId}`, 'liquidacion.xlsx')
      .then((nombre) => notificar({ mensaje: `Descarga lista: ${nombre}` }))
      .catch(() => notificar({ mensaje: 'No se pudo descargar el archivo.' }));
  }, [trabajo.data, notificar]);

  const solicitar = async (ruta) => {
    setSolicitando(true);
    try {
      const respuesta = await api(ruta);
      setTrabajoId(respuesta?.trabajo?.id ?? null);
    } catch (err) {
      notificar({ mensaje: err?.message ?? 'No se pudo iniciar la exportación.' });
    } finally {
      setSolicitando(false);
    }
  };

  const enProceso =
    solicitando ||
    (trabajoId != null &&
      (!trabajo.data || !['terminado', 'fallido'].includes(trabajo.data.estado)));

  return { solicitar, enProceso };
}

// --- Piezas compartidas ---------------------------------------------------------

function TarjetasDeTotales({ datos }) {
  return (
    <div className={estilos.tarjetas}>
      <TarjetaIndicador
        titulo="Subtotal"
        valor={formatearPesos(datos.subtotal)}
        detalle={`${datos.registros} registros`}
      />
      <TarjetaIndicador titulo="Impuestos" valor={formatearPesos(datos.impuestos)} />
      <TarjetaIndicador
        titulo="Ajustes"
        valor={formatearPesos(datos.valor_ajustes)}
        detalle={
          datos.ajustes_incluidos
            ? `${datos.ajustes_incluidos} ajuste${datos.ajustes_incluidos === 1 ? '' : 's'} de solo valor`
            : 'Sin ajustes de solo valor'
        }
      />
      <TarjetaIndicador
        titulo="Total"
        valor={formatearPesos(datos.total)}
        detalle="Redondeado a pesos al final"
      />
    </div>
  );
}

function AvisoDePendientes({ pendientes }) {
  if (!pendientes) return null;
  return (
    <Aviso
      tipo="Atencion"
      titulo="Actualizando cálculos…"
      detalle="Hay eventos de liquidación pendientes de procesar; los totales pueden cambiar."
    />
  );
}

function BadgeDeEstado({ estado }) {
  return (
    <Chip
      texto={estado === 'final' ? 'Final' : 'Provisional'}
      tipo={estado === 'final' ? 'FiltroActivo' : 'Filtro'}
    />
  );
}

function BotonesDeDescarga({ alFactura, alMatriz, enProceso }) {
  return (
    <div className={estilos.acciones}>
      <Boton
        tipo="Secundario"
        texto={enProceso ? 'Generando…' : 'Factura (Excel)'}
        deshabilitado={enProceso}
        alHacerClic={alFactura}
      />
      <Boton
        tipo="Secundario"
        texto={enProceso ? 'Generando…' : 'Matriz (Excel)'}
        deshabilitado={enProceso}
        alHacerClic={alMatriz}
      />
    </div>
  );
}

function valorDeDimension(grupo, dimension) {
  if (dimension === 'fecha') {
    return grupo.fecha ? formatearFechaLarga(grupo.fecha) : 'Sin dato';
  }
  return grupo[dimension] ?? 'Sin dato';
}

function TablaDeGrupos({ grupos, dimensiones, incluirNoLiquidable }) {
  const columnas = [
    ...dimensiones.map((dimension) => ({
      clave: dimension,
      titulo: etiquetaDimension(dimension),
      render: (grupo) => valorDeDimension(grupo, dimension),
    })),
    { clave: 'registros', titulo: 'Registros' },
    { clave: 'valor', titulo: 'Valor', render: (grupo) => formatearPesos(grupo.valor) },
    { clave: 'impuestos', titulo: 'Impuestos', render: (grupo) => formatearPesos(grupo.impuestos) },
    ...(incluirNoLiquidable
      ? [
          {
            clave: 'valor_no_liquidable',
            titulo: 'No liquidable',
            render: (grupo) => formatearPesos(grupo.valor_no_liquidable),
          },
        ]
      : []),
  ];
  const filas = grupos.map((grupo, indice) => ({
    ...grupo,
    id: `${dimensiones.map((d) => grupo[d] ?? grupo[`${d}_id`] ?? 'sin-dato').join('-')}-${indice}`,
  }));

  return (
    <Tabla
      columnas={columnas}
      filas={filas}
      mapearAMovil={(grupo) => ({
        titulo: dimensiones.map((d) => valorDeDimension(grupo, d)).join(' · '),
        detalle: `${grupo.registros} registros`,
        valor: formatearPesos(grupo.valor),
      })}
    />
  );
}

function TablaResumenDelPeriodo({ resumen }) {
  const filas = Object.entries(resumen ?? {}).flatMap(([dimension, items]) =>
    (items ?? []).map((item) => ({
      id: `${dimension}-${item.valor}`,
      dimension,
      valor: item.nombre ?? item.valor ?? 'Sin dato',
      registros: item.registros,
      total: item.total,
    }))
  );
  const columnas = [
    {
      clave: 'dimension',
      titulo: 'Dimensión',
      render: (fila) => etiquetaDimension(fila.dimension),
    },
    { clave: 'valor', titulo: 'Valor' },
    { clave: 'registros', titulo: 'Registros' },
    { clave: 'total', titulo: 'Total', render: (fila) => formatearPesos(fila.total) },
  ];

  return (
    <Tabla
      columnas={columnas}
      filas={filas}
      mapearAMovil={(fila) => ({
        titulo: `${etiquetaDimension(fila.dimension)} · ${fila.valor}`,
        detalle: `${fila.registros} registros`,
        valor: formatearPesos(fila.total),
      })}
    />
  );
}

function TablaDeServicios({ consulta, alCambiarPagina }) {
  const columnas = [
    { clave: 'fecha', titulo: 'Fecha', render: (fila) => formatearFechaCorta(fila.fecha) },
    { clave: 'franja', titulo: 'Franja', render: (fila) => fila.franja ?? '—' },
    { clave: 'concepto', titulo: 'Concepto', render: (fila) => etiquetaConcepto(fila.concepto) },
    { clave: 'producto', titulo: 'Producto', render: (fila) => fila.producto ?? '—' },
    {
      clave: 'lugar',
      titulo: 'Área y servicio',
      render: (fila) => [fila.area, fila.servicio].filter(Boolean).join(' · ') || '—',
    },
    { clave: 'cantidad', titulo: 'Cantidad' },
    {
      clave: 'valor_unitario',
      titulo: 'Valor unitario',
      render: (fila) => formatearPesos(fila.valor_unitario),
    },
    { clave: 'valor', titulo: 'Valor', render: (fila) => formatearPesos(fila.valor) },
    {
      clave: 'valor_impuesto',
      titulo: 'Impuesto',
      render: (fila) => formatearPesos(fila.valor_impuesto),
    },
    {
      clave: 'estado',
      titulo: 'Estado',
      render: (fila) =>
        fila.liquidable ? 'Liquidable' : etiquetaNoLiquidable(fila.motivo_no_liquidable),
    },
  ];
  const totalPaginas = Math.max(
    1,
    Math.ceil((consulta.data.total ?? 0) / (consulta.data.tamano || TAMANO_TABLA))
  );

  return (
    <Tabla
      columnas={columnas}
      filas={consulta.data.elementos}
      mapearAMovil={(fila) => ({
        titulo: `${formatearFechaCorta(fila.fecha)} · ${fila.franja ?? '—'}`,
        detalle: `${etiquetaConcepto(fila.concepto)} · ${fila.producto ?? '—'}`,
        valor: formatearPesos(fila.valor),
      })}
      paginacion={{
        pagina: consulta.data.pagina,
        tamano: consulta.data.tamano,
        totalPaginas,
      }}
      alCambiarPagina={alCambiarPagina}
    />
  );
}

// --- Liquidación de un periodo --------------------------------------------------

function LiquidacionDePeriodo({ propsPantalla, periodoId }) {
  const consulta = useLiquidacionPeriodo(periodoId);
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (datos) => !datos,
    tituloVacio: 'Periodo no encontrado',
    detalleVacio: 'El periodo no existe o ya no está disponible.',
  });

  const guardados = leerPreferencias().filtrosPorVista[VISTA_PERIODO] ?? {};
  const [liquidable, setLiquidable] = useState(guardados.liquidable ?? 'true');
  const [pagina, setPagina] = useState(1);

  const datos = estado.listo ? consulta.data : null;
  const { solicitar, enProceso } = useDescargaExportacion();
  const periodo = datos?.periodo;

  useEffect(() => {
    guardarFiltrosVista(VISTA_PERIODO, { liquidable });
  }, [liquidable]);

  const servicios = useServiciosPrestados({
    desde: periodo?.desde,
    hasta: periodo?.hasta,
    liquidable,
    pagina,
    tamano: TAMANO_TABLA,
  });
  const estadoServicios = useEstadoDeConsulta(servicios, {
    estaVacio: (respuesta) => !respuesta?.elementos?.length,
    tituloVacio: 'Sin servicios prestados',
    detalleVacio: 'No hay servicios con este filtro en el periodo.',
  });

  const exportar = (plantilla) =>
    solicitar(`/periodos/${periodoId}/liquidacion/exportar?formato=xlsx&plantilla=${plantilla}`);

  return (
    <Pantalla
      {...propsPantalla}
      slotCampana={<Campana rolBase={propsPantalla.rolBase} />}
      horario="NoAplica"
      migas={[
        { texto: 'Periodos de liquidación', a: '/hoteleria/periodos' },
        { texto: periodo?.nombre ?? 'Periodo' },
        { texto: 'Liquidación' },
      ]}
      titulo="Detalle del periodo"
      subtitulo={
        periodo
          ? `${formatearFechaLarga(periodo.desde)} a ${formatearFechaLarga(periodo.hasta)}`
          : undefined
      }
      estado={datos ? <BadgeDeEstado estado={datos.estado} /> : undefined}
      accionesSecundarias={
        datos ? (
          <BotonesDeDescarga
            alFactura={() => exportar('factura')}
            alMatriz={() => exportar('matriz')}
            enProceso={enProceso}
          />
        ) : undefined
      }
    >
      {!estado.listo ? (
        estado.elemento
      ) : (
        <>
          <AvisoDePendientes pendientes={datos.pendientes} />
          <TarjetasDeTotales datos={datos} />
          <ActualizadoA fecha={datos.calculada_en} />

          <Seccion titulo="Resumen del periodo">
            <TablaResumenDelPeriodo resumen={datos.resumen} />
          </Seccion>

          <Seccion titulo="Servicios prestados">
            <div className={estilos.filtros}>
              <Selector
                etiqueta="Mostrar"
                valor={liquidable}
                alCambiar={(valor) => {
                  setLiquidable(valor);
                  setPagina(1);
                }}
                opciones={OPCIONES_LIQUIDABLE}
                nombre="liquidable"
              />
            </div>
            {!estadoServicios.listo ? (
              estadoServicios.elemento
            ) : (
              <TablaDeServicios consulta={servicios} alCambiarPagina={setPagina} />
            )}
          </Seccion>
        </>
      )}
    </Pantalla>
  );
}

// --- Liquidación por rango ------------------------------------------------------

function filtrosIniciales() {
  const base = {
    ...rangoPorDefecto(),
    agrupar_por: [],
    concepto: '',
    solicitante: '',
    incluir_no_liquidable: false,
    liquidable: 'true',
  };
  const guardados = leerPreferencias().filtrosPorVista[VISTA_RANGO] ?? {};
  return {
    ...base,
    ...guardados,
    agrupar_por: Array.isArray(guardados.agrupar_por) ? guardados.agrupar_por.slice(0, 2) : [],
  };
}

function LiquidacionPorRango({ propsPantalla }) {
  const [filtros, setFiltros] = useState(filtrosIniciales);
  const [pagina, setPagina] = useState(1);
  const { solicitar, enProceso } = useDescargaExportacion();

  useEffect(() => {
    guardarFiltrosVista(VISTA_RANGO, filtros);
  }, [filtros]);

  const { agrupar_por: agruparPor } = filtros;
  const filtrosLiquidacion = useMemo(
    () => ({
      desde: filtros.desde,
      hasta: filtros.hasta,
      agrupar_por: agruparPor,
      concepto: filtros.concepto || undefined,
      solicitante: filtros.solicitante || undefined,
      incluir_no_liquidable: filtros.incluir_no_liquidable,
    }),
    [
      filtros.desde,
      filtros.hasta,
      agruparPor,
      filtros.concepto,
      filtros.solicitante,
      filtros.incluir_no_liquidable,
    ]
  );

  const consulta = useLiquidacionRango(filtrosLiquidacion);
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: () => false,
    mensajeCargando: 'Calculando la liquidación del rango…',
  });

  const servicios = useServiciosPrestados({
    desde: filtros.desde,
    hasta: filtros.hasta,
    concepto: filtros.concepto || undefined,
    liquidable: filtros.liquidable,
    pagina,
    tamano: TAMANO_TABLA,
  });
  const estadoServicios = useEstadoDeConsulta(servicios, {
    estaVacio: (respuesta) => !respuesta?.elementos?.length,
    tituloVacio: 'Sin servicios prestados',
    detalleVacio: 'No hay servicios con estos filtros en el rango.',
  });

  const cambiar = (clave) => (valor) => {
    setFiltros((actuales) => ({ ...actuales, [clave]: valor }));
    setPagina(1);
  };

  const cambiarDimension = (indice) => (valor) => {
    setFiltros((actuales) => {
      const actualesDimensiones = actuales.agrupar_por.filter(Boolean);
      let siguientes;
      if (indice === 0) {
        siguientes = valor
          ? [valor, ...actualesDimensiones.slice(1).filter((d) => d !== valor)]
          : actualesDimensiones.slice(1);
      } else {
        siguientes = valor ? [actualesDimensiones[0], valor] : [actualesDimensiones[0]];
      }
      return { ...actuales, agrupar_por: siguientes.filter(Boolean).slice(0, 2) };
    });
    setPagina(1);
  };

  const restablecer = () => {
    restablecerFiltrosVista(VISTA_RANGO);
    setFiltros(filtrosIniciales());
    setPagina(1);
  };

  const exportar = (plantilla) =>
    solicitar(
      `/liquidacion/exportar${construirConsulta(
        { desde: filtros.desde, hasta: filtros.hasta, formato: 'xlsx', plantilla },
        ['desde', 'hasta', 'formato', 'plantilla']
      )}`
    );

  const datos = estado.listo ? consulta.data : null;
  const dimensiones = datos?.agrupar_por ?? [];

  return (
    <Pantalla
      {...propsPantalla}
      slotCampana={<Campana rolBase={propsPantalla.rolBase} />}
      horario="NoAplica"
      migas={[
        { texto: 'Periodos de liquidación', a: '/hoteleria/periodos' },
        { texto: 'Liquidación por rango' },
      ]}
      titulo="Liquidación por rango"
      subtitulo="Totales de lo servido entre dos fechas, con hasta dos dimensiones."
      accionesSecundarias={
        <BotonesDeDescarga
          alFactura={() => exportar('factura')}
          alMatriz={() => exportar('matriz')}
          enProceso={enProceso}
        />
      }
    >
      <div className={estilos.filtros}>
        <CampoTexto
          etiqueta="Desde"
          fecha
          nombre="desde"
          valor={filtros.desde}
          alCambiar={cambiar('desde')}
        />
        <CampoTexto
          etiqueta="Hasta"
          fecha
          nombre="hasta"
          valor={filtros.hasta}
          alCambiar={cambiar('hasta')}
        />
        <Selector
          etiqueta="Agrupar por"
          valor={agruparPor[0] ?? ''}
          alCambiar={cambiarDimension(0)}
          opciones={DIMENSIONES}
          placeholder="Sin agrupar"
          nombre="agrupar_por_1"
        />
        <Selector
          etiqueta="Segunda dimensión"
          valor={agruparPor[1] ?? ''}
          alCambiar={cambiarDimension(1)}
          opciones={DIMENSIONES.filter((d) => d.valor !== agruparPor[0])}
          placeholder="Ninguna"
          nombre="agrupar_por_2"
        />
        <Selector
          etiqueta="Concepto"
          valor={filtros.concepto}
          alCambiar={cambiar('concepto')}
          opciones={CONCEPTOS}
          placeholder="Todos"
          nombre="concepto"
        />
        <Selector
          etiqueta="Solicitante"
          valor={filtros.solicitante}
          alCambiar={cambiar('solicitante')}
          opciones={SOLICITANTES}
          placeholder="Todos"
          nombre="solicitante"
        />
        <label className={estilos.casilla}>
          <input
            type="checkbox"
            checked={filtros.incluir_no_liquidable}
            onChange={(evento) => cambiar('incluir_no_liquidable')(evento.target.checked)}
          />{' '}
          Incluir no liquidable en los totales
        </label>
      </div>
      <div className={estilos.accionesFiltros}>
        <Boton tipo="Secundario" texto="Restablecer filtros" alHacerClic={restablecer} />
      </div>

      <AvisoDePendientes pendientes={datos?.pendientes} />

      {!estado.listo ? (
        estado.elemento
      ) : (
        <>
          <TarjetasDeTotales datos={datos} />
          <ActualizadoA fecha={datos.calculada_en} />

          {filtros.incluir_no_liquidable ? (
            <p className={estilos.nota}>
              {datos.registros_no_liquidables ?? 0} registros no liquidables ·{' '}
              {formatearPesos(datos.valor_no_liquidable)}
            </p>
          ) : null}

          {dimensiones.length > 0 ? (
            <Seccion titulo={`Agrupado por ${dimensiones.map(etiquetaDimension).join(' y ')}`}>
              <TablaDeGrupos
                grupos={datos.grupos ?? []}
                dimensiones={dimensiones}
                incluirNoLiquidable={filtros.incluir_no_liquidable}
              />
            </Seccion>
          ) : null}

          <Seccion titulo="Servicios prestados">
            <div className={estilos.filtros}>
              <Selector
                etiqueta="Mostrar"
                valor={filtros.liquidable}
                alCambiar={cambiar('liquidable')}
                opciones={OPCIONES_LIQUIDABLE}
                nombre="liquidable"
              />
            </div>
            {!estadoServicios.listo ? (
              estadoServicios.elemento
            ) : (
              <TablaDeServicios consulta={servicios} alCambiarPagina={setPagina} />
            )}
          </Seccion>
        </>
      )}
    </Pantalla>
  );
}

export function DetalleLiquidacionPage({ propsPantalla }) {
  // La ruta del periodo trae `:id`; la del rango (`/hoteleria/liquidacion`) no.
  const { id: idDeRuta } = useParams();
  const coincidencia = useMatch('/hoteleria/periodos/:id/liquidacion');
  const id = idDeRuta ?? coincidencia?.params.id;
  if (id) return <LiquidacionDePeriodo propsPantalla={propsPantalla} periodoId={id} />;
  return <LiquidacionPorRango propsPantalla={propsPantalla} />;
}
