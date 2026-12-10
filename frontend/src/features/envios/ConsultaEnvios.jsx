import { useMemo, useState } from 'react';
import { Link } from 'react-router';
import {
  Boton,
  CampoTexto,
  Selector,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { formatearFechaCorta, formatearHora } from '../../formato.js';
import { useFranjas } from '../parametros/index.js';
import {
  aplanarServicios,
  etiquetaModo,
  etiquetaOrigen,
  hoyBogota,
  MODOS_ENVIO,
  OPCIONES_TARDIO,
  ORIGENES_ENVIO,
  useEnvios,
  useServiciosFiltro,
} from './api.js';
import estilos from './Envios.module.css';

const VACIOS = { franja_id: '', servicio_id: '', seccion_id: '', modo: '', origen: '', tardio: '' };

function textoLugar(e) {
  return [e.servicio?.nombre, e.seccion?.nombre].filter(Boolean).join(' · ') || '—';
}

function textoConfirmacion(e) {
  return `${e.confirmado_por?.nombre ?? '—'} · ${formatearHora(e.confirmado_en)}`;
}

/** Recorta una fecha ISO al `rango` del periodo (P8): fuera de él la consulta no aplica. */
function dentroDelRango(valor, rango) {
  if (!rango || !valor) return valor;
  if (valor < rango.desde) return rango.desde;
  if (valor > rango.hasta) return rango.hasta;
  return valor;
}

/**
 * Historial de envíos reutilizable [PLAN «Trabajo repetido»]: el historial del contratista,
 * el de Hotelería y «Datos del periodo · Envíos» (P8) usan esta misma consulta. No trae
 * acciones: la página decide cuáles poner. Con `rango` (`{ desde, hasta }`, P8) las fechas
 * empiezan y se quedan dentro del periodo.
 */
export function ConsultaEnvios({ rutaDetalle, incluirRangoFechas = true, rango }) {
  const hoy = hoyBogota();
  const inicial = rango ?? { desde: hoy, hasta: hoy };
  const [filtros, setFiltros] = useState(VACIOS);
  const [fechas, setFechas] = useState(inicial);
  const [q, setQ] = useState('');
  const [pagina, setPagina] = useState(1);

  const franjas = useFranjas(undefined);
  const servicios = useServiciosFiltro();
  const listaServicios = aplanarServicios(servicios.data);
  const secciones =
    listaServicios.find((s) => String(s.id) === filtros.servicio_id)?.secciones ?? [];

  const consultaFiltros = useMemo(
    () => ({
      ...filtros,
      desde: fechas.desde,
      hasta: fechas.hasta,
      q: q.trim() || undefined,
      pagina,
      tamano: 50,
    }),
    [filtros, fechas, q, pagina]
  );
  const consulta = useEnvios(consultaFiltros);
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos?.length,
    tituloVacio: 'Sin envíos',
    detalleVacio: 'No hay envíos con estos filtros.',
  });

  const cambiarFiltro = (clave) => (valor) => {
    setFiltros((f) => ({
      ...f,
      [clave]: valor,
      ...(clave === 'servicio_id' ? { seccion_id: '' } : {}),
    }));
    setPagina(1);
  };

  const cambiarFecha = (clave) => (valor) => {
    setFechas((f) => ({ ...f, [clave]: dentroDelRango(valor, rango) }));
    setPagina(1);
  };

  const restablecer = () => {
    setFiltros(VACIOS);
    setFechas(inicial);
    setQ('');
    setPagina(1);
  };

  const columnas = [
    { clave: 'fecha', titulo: 'Fecha', render: (e) => formatearFechaCorta(e.fecha) },
    { clave: 'franja', titulo: 'Franja', render: (e) => e.franja?.nombre ?? '—' },
    { clave: 'lugar', titulo: 'Piso y sección', render: textoLugar },
    { clave: 'modo', titulo: 'Modo', render: (e) => etiquetaModo(e.modo) },
    { clave: 'elementos', titulo: 'Elementos', render: (e) => e.elementos },
    { clave: 'tardio', titulo: 'Tardío', render: (e) => (e.tardio ? 'Sí' : 'No') },
    { clave: 'origen', titulo: 'Origen', render: (e) => etiquetaOrigen(e.origen) },
    { clave: 'confirmado', titulo: 'Confirmado', render: textoConfirmacion },
    {
      clave: 'acciones',
      titulo: 'Acción',
      render: (e) => (
        <Link to={rutaDetalle(e.id)} className={estilos.enlaceAccion}>
          Ver detalle
        </Link>
      ),
    },
  ];

  return (
    <>
      <div className={estilos.filtros}>
        {incluirRangoFechas ? (
          <>
            <CampoTexto
              etiqueta="Desde"
              fecha
              valor={fechas.desde}
              alCambiar={cambiarFecha('desde')}
              nombre="desde"
              min={rango?.desde}
              max={rango?.hasta}
            />
            <CampoTexto
              etiqueta="Hasta"
              fecha
              valor={fechas.hasta}
              alCambiar={cambiarFecha('hasta')}
              nombre="hasta"
              min={rango?.desde}
              max={rango?.hasta}
            />
          </>
        ) : null}
        <Selector
          etiqueta="Franja"
          valor={filtros.franja_id}
          alCambiar={cambiarFiltro('franja_id')}
          opciones={(franjas.data?.elementos ?? []).map((f) => ({
            valor: String(f.id),
            etiqueta: f.nombre,
          }))}
          placeholder="Todas"
          nombre="franja_id"
        />
        <Selector
          etiqueta="Piso"
          valor={filtros.servicio_id}
          alCambiar={cambiarFiltro('servicio_id')}
          opciones={listaServicios.map((s) => ({ valor: String(s.id), etiqueta: s.nombre }))}
          placeholder="Todos"
          nombre="servicio_id"
        />
        <Selector
          etiqueta="Sección"
          valor={filtros.seccion_id}
          alCambiar={cambiarFiltro('seccion_id')}
          opciones={secciones.map((s) => ({ valor: String(s.id), etiqueta: s.nombre }))}
          placeholder="Todas"
          deshabilitado={!filtros.servicio_id}
          nombre="seccion_id"
        />
        <Selector
          etiqueta="Modo"
          valor={filtros.modo}
          alCambiar={cambiarFiltro('modo')}
          opciones={MODOS_ENVIO}
          placeholder="Todos"
          nombre="modo"
        />
        <Selector
          etiqueta="Origen"
          valor={filtros.origen}
          alCambiar={cambiarFiltro('origen')}
          opciones={ORIGENES_ENVIO}
          placeholder="Todos"
          nombre="origen"
        />
        <Selector
          etiqueta="Tardío"
          valor={filtros.tardio}
          alCambiar={cambiarFiltro('tardio')}
          opciones={OPCIONES_TARDIO}
          placeholder="Todos"
          nombre="tardio"
        />
        <CampoTexto
          etiqueta="Buscar"
          valor={q}
          alCambiar={(v) => {
            setQ(v);
            setPagina(1);
          }}
          placeholder="Código o nombre de sección"
          opcional
          nombre="q"
        />
      </div>
      <div className={estilos.accionesFiltros}>
        <Boton tipo="Secundario" texto="Restablecer filtros" alHacerClic={restablecer} />
      </div>

      {!estado.listo ? (
        estado.elemento
      ) : (
        <Tabla
          columnas={columnas}
          filas={consulta.data.elementos}
          mapearAMovil={(e) => ({
            titulo: `${e.franja?.nombre ?? '—'} · ${formatearFechaCorta(e.fecha)}`,
            detalle: `${textoLugar(e)} · ${textoConfirmacion(e)}`,
            valor: e.tardio ? 'Tardío' : etiquetaModo(e.modo),
            a: rutaDetalle(e.id),
          })}
          paginacion={{
            pagina: consulta.data.pagina,
            tamano: consulta.data.tamano,
            totalPaginas: Math.max(
              1,
              Math.ceil((consulta.data.total ?? 0) / (consulta.data.tamano || 50))
            ),
          }}
          alCambiarPagina={setPagina}
        />
      )}
    </>
  );
}
