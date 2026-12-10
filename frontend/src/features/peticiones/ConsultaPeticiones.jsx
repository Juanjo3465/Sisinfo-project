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
import {
  guardarFiltrosVista,
  leerPreferencias,
  restablecerFiltrosVista,
} from '../../preferencias.js';
import { useFranjas } from '../parametros/index.js';
import {
  aplanarServicios,
  ESTADOS_PETICION,
  etiquetaEstado,
  hoyBogota,
  usePeticiones,
  useServiciosFiltro,
} from './api.js';
import estilos from './Peticiones.module.css';

// Solo se guardan filtros de catálogo. La búsqueda `q` (paciente, historia, cama) y las
// fechas NO se guardan: la búsqueda puede llevar datos personales (Ley 1581) y la fecha
// guardada de otro día confundiría la vista diaria.
const FILTROS_PERSISTIDOS = ['franja_id', 'servicio_id', 'seccion_id', 'estado', 'es_dieta'];

const VACIOS = Object.fromEntries(FILTROS_PERSISTIDOS.map((c) => [c, '']));

const OPCIONES_TIPO = [
  { valor: 'false', etiqueta: 'Adicional' },
  { valor: 'true', etiqueta: 'Dieta' },
];

function leerGuardados(vistaId) {
  const guardados = leerPreferencias().filtrosPorVista?.[vistaId] ?? {};
  return Object.fromEntries(
    FILTROS_PERSISTIDOS.map((c) => [c, guardados[c] != null ? String(guardados[c]) : ''])
  );
}

function textoPaciente(p) {
  return p.paciente?.nombre ?? `Paciente #${p.paciente?.id ?? '—'}`;
}

function textoUbicacion(p) {
  const partes = [p.cama?.codigo ? `Cama ${p.cama.codigo}` : null, p.seccion?.nombre];
  return partes.filter(Boolean).join(' · ') || '—';
}

function textoProducto(p) {
  return `${p.producto?.nombre ?? '—'} ×${p.cantidad}`;
}

function textoEntrega(p) {
  if (p.entrega_tipo === 'ahora') return `Ahora · ${formatearHora(p.hora_entrega)}`;
  return `${p.franja?.nombre ?? '—'} · ${formatearHora(p.hora_entrega)}`;
}

/** Recorta una fecha ISO al `rango` del periodo (P8): fuera de él la consulta no aplica. */
function dentroDelRango(valor, rango) {
  if (!rango || !valor) return valor;
  if (valor < rango.desde) return rango.desde;
  if (valor > rango.hasta) return rango.hasta;
  return valor;
}

/**
 * Consulta de peticiones extra reutilizable [PLAN «Trabajo repetido»]:
 * `PeticionesExtraPage` (modo `dia`), `HistorialPeticionesExtraPage` y el contenedor de P8
 * (modo `rango`). No trae acciones de escritura: las pone cada página según el permiso.
 * Con `rango` (`{ desde, hasta }`, P8) las fechas empiezan y se quedan dentro del periodo.
 */
export function ConsultaPeticiones({ vistaId, modo = 'dia', rutaDetalle, rango }) {
  const hoy = hoyBogota();
  const inicial = rango ?? { desde: hoy, hasta: hoy };
  const [filtros, setFiltros] = useState(() => leerGuardados(vistaId));
  const [fechas, setFechas] = useState(inicial);
  const [q, setQ] = useState('');
  const [pagina, setPagina] = useState(1);

  const franjas = useFranjas(modo === 'dia' ? fechas.desde : undefined);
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
  const consulta = usePeticiones(consultaFiltros);
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos?.length,
    tituloVacio: 'Sin peticiones extra',
    detalleVacio: 'No hay peticiones con estos filtros.',
  });

  const cambiarFiltro = (clave) => (valor) => {
    const siguiente = {
      ...filtros,
      [clave]: valor,
      // Al cambiar de piso, la sección anterior ya no aplica.
      ...(clave === 'servicio_id' ? { seccion_id: '' } : {}),
    };
    setFiltros(siguiente);
    setPagina(1);
    guardarFiltrosVista(
      vistaId,
      Object.fromEntries(Object.entries(siguiente).filter(([, v]) => v !== ''))
    );
  };

  const cambiarFecha = (clave) => (valor) => {
    const fecha = dentroDelRango(valor, rango);
    setFechas((f) => (modo === 'dia' ? { desde: fecha, hasta: fecha } : { ...f, [clave]: fecha }));
    setPagina(1);
  };

  const restablecer = () => {
    restablecerFiltrosVista(vistaId);
    setFiltros(VACIOS);
    setFechas(inicial);
    setQ('');
    setPagina(1);
  };

  const enlace = (p) => (
    <Link to={rutaDetalle(p.id)} className={estilos.enlaceAccion}>
      Ver detalle
    </Link>
  );

  const columnas = [
    ...(modo === 'rango'
      ? [{ clave: 'fecha', titulo: 'Fecha', render: (p) => formatearFechaCorta(p.fecha) }]
      : []),
    {
      clave: 'paciente',
      titulo: 'Paciente',
      render: (p) => (
        <>
          <strong>{textoPaciente(p)}</strong>
          <span className={`${estilos.subtexto} texto-leyenda`}>{textoUbicacion(p)}</span>
        </>
      ),
    },
    { clave: 'producto', titulo: 'Producto', render: textoProducto },
    { clave: 'entrega', titulo: 'Entrega', render: textoEntrega },
    { clave: 'estado', titulo: 'Estado', render: (p) => etiquetaEstado(p.estado) },
    {
      clave: 'registrada_por',
      titulo: 'Pedida por',
      render: (p) => p.registrada_por?.nombre ?? '—',
    },
    { clave: 'acciones', titulo: 'Acción', render: enlace },
  ];

  return (
    <>
      <div className={estilos.filtros}>
        {modo === 'dia' ? (
          <CampoTexto
            etiqueta="Fecha"
            fecha
            valor={fechas.desde}
            alCambiar={cambiarFecha('desde')}
            nombre="fecha"
          />
        ) : (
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
        )}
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
          etiqueta="Estado"
          valor={filtros.estado}
          alCambiar={cambiarFiltro('estado')}
          opciones={ESTADOS_PETICION}
          placeholder="Todos"
          nombre="estado"
        />
        <Selector
          etiqueta="Tipo"
          valor={filtros.es_dieta}
          alCambiar={cambiarFiltro('es_dieta')}
          opciones={OPCIONES_TIPO}
          placeholder="Todos"
          nombre="es_dieta"
        />
        <CampoTexto
          etiqueta="Buscar"
          valor={q}
          alCambiar={(v) => {
            setQ(v);
            setPagina(1);
          }}
          placeholder="Paciente, historia o cama"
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
          mapearAMovil={(p) => ({
            titulo: textoProducto(p),
            detalle: `${textoPaciente(p)} · ${textoEntrega(p)}`,
            valor: etiquetaEstado(p.estado),
            a: rutaDetalle(p.id),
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
