import { useState } from 'react';
import { Link } from 'react-router';
import { Pantalla } from '../../components/layout/index.js';
import {
  CampoTexto,
  Seccion,
  Selector,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { formatearFechaHora } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import { etiquetaCambio, etiquetaOrigen, useCambiosConvenios } from './api.js';
import estilos from './Convenios.module.css';

const OPCIONES_ORIGEN = [
  { valor: 'formulario', etiqueta: 'Formulario' },
  { valor: 'excel', etiqueta: 'Excel' },
];

const OPCIONES_CAMBIO = [
  { valor: 'creado', etiqueta: 'Creado' },
  { valor: 'cupos', etiqueta: 'Cupos' },
  { valor: 'fechas_especiales', etiqueta: 'Fechas especiales' },
  { valor: 'tipo_menu', etiqueta: 'Tipo de menú' },
  { valor: 'servicio', etiqueta: 'Especialidad' },
  { valor: 'observaciones', etiqueta: 'Observaciones' },
  { valor: 'terminado', etiqueta: 'Terminado' },
];

export function HistorialConveniosPage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;

  const [desde, setDesde] = useState('');
  const [hasta, setHasta] = useState('');
  const [mes, setMes] = useState('');
  const [cambio, setCambio] = useState('');
  const [origen, setOrigen] = useState('');
  const [q, setQ] = useState('');
  const [pagina, setPagina] = useState(1);

  const consulta = useCambiosConvenios({
    desde: desde || undefined,
    hasta: hasta || undefined,
    mes: mes || undefined,
    cambio: cambio || undefined,
    origen: origen || undefined,
    q: q.trim() || undefined,
    pagina,
    tamano: 50,
  });

  const estadoConsulta = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos?.length,
    tituloVacio: 'Sin cambios en el rango seleccionado',
    descripcionVacio: 'Ajusta los filtros de fecha, origen o médico para ver más registros.',
  });

  const columnas = [
    {
      clave: 'fecha_texto',
      titulo: 'Fecha',
      render: (fila) => formatearFechaHora(fila.en),
    },
    {
      clave: 'medico_nombre',
      titulo: 'Médico',
      render: (fila) =>
        fila.medico ? (
          <div>
            <strong>{fila.medico.nombre_completo}</strong>
            <span className={`${estilos.subtexto} texto-leyenda`}>{fila.medico.documento}</span>
          </div>
        ) : (
          '—'
        ),
    },
    { clave: 'mes', titulo: 'Mes' },
    {
      clave: 'cambio_texto',
      titulo: 'Cambio',
      render: (fila) => etiquetaCambio(fila.cambio),
    },
    {
      clave: 'origen_texto',
      titulo: 'Origen',
      render: (fila) => etiquetaOrigen(fila.origen),
    },
    {
      clave: 'usuario_nombre',
      titulo: 'Usuario',
      render: (fila) => fila.usuario_nombre ?? `Usuario #${fila.usuario_id}`,
    },
    {
      clave: 'motivo',
      titulo: 'Motivo',
      render: (fila) => fila.motivo ?? '—',
    },
    {
      clave: 'acciones',
      titulo: 'Acción',
      render: (fila) => (
        <Link to={`/docencia/convenios/${fila.convenio_id}`} className={estilos.enlaceAccion}>
          Ver detalle
        </Link>
      ),
    },
  ];

  const cambiarFiltro = (setter) => (valor) => {
    setter(valor);
    setPagina(1);
  };

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual ?? '/docencia/historiales/convenios'}
      horario="NoAplica"
      migas={[
        { texto: 'Convenios del mes', a: '/docencia/convenios' },
        { texto: 'Historial de convenios' },
      ]}
      titulo="Historial de convenios"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <Seccion titulo="Cambios registrados">
        <div className={estilos.filtros}>
          <CampoTexto
            etiqueta="Desde"
            fecha
            valor={desde}
            alCambiar={cambiarFiltro(setDesde)}
            opcional
            nombre="desde"
          />
          <CampoTexto
            etiqueta="Hasta"
            fecha
            valor={hasta}
            alCambiar={cambiarFiltro(setHasta)}
            opcional
            nombre="hasta"
          />
          <CampoTexto
            etiqueta="Mes del convenio"
            tipo="month"
            valor={mes}
            alCambiar={cambiarFiltro(setMes)}
            opcional
            nombre="mes"
          />
          <Selector
            etiqueta="Tipo de cambio"
            valor={cambio}
            alCambiar={cambiarFiltro(setCambio)}
            opciones={OPCIONES_CAMBIO}
            placeholder="Todos"
            nombre="cambio"
          />
          <Selector
            etiqueta="Origen"
            valor={origen}
            alCambiar={cambiarFiltro(setOrigen)}
            opciones={OPCIONES_ORIGEN}
            placeholder="Todos"
            nombre="origen"
          />
          <CampoTexto
            etiqueta="Buscar médico"
            valor={q}
            alCambiar={cambiarFiltro(setQ)}
            placeholder="Nombre o documento"
            opcional
            nombre="q"
          />
        </div>

        {!estadoConsulta.listo ? (
          estadoConsulta.elemento
        ) : (
          <Tabla
            columnas={columnas}
            filas={consulta.data.elementos.map((ch) => ({
              ...ch,
              fecha_texto: formatearFechaHora(ch.en),
              medico_nombre: ch.medico?.nombre_completo ?? '—',
              cambio_texto: etiquetaCambio(ch.cambio),
              origen_texto: etiquetaOrigen(ch.origen),
            }))}
            mapearAMovil={(fila) => ({
              titulo: `${fila.medico?.nombre_completo ?? 'Convenio'} · ${etiquetaCambio(fila.cambio)}`,
              detalle: `${formatearFechaHora(fila.en)} · ${etiquetaOrigen(fila.origen)} · ${fila.motivo ?? 'Sin motivo'}`,
              valor: fila.mes,
              a: `/docencia/convenios/${fila.convenio_id}`,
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
      </Seccion>
    </Pantalla>
  );
}
