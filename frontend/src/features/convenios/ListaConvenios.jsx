import { useState } from 'react';
import { Link, useNavigate } from 'react-router';
import { ConPermiso } from '../../api/sesion.jsx';
import {
  Boton,
  CampoTexto,
  Seccion,
  Selector,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { formatearFechaLarga } from '../../formato.js';
import { mesActualIso, useConvenios, useServiciosMedicos } from './api.js';
import estilos from './Convenios.module.css';

const OPCIONES_ESTADO = [
  { valor: 'vigente', etiqueta: 'Vigente' },
  { valor: 'terminado', etiqueta: 'Terminado' },
];

const OPCIONES_MENU = [
  { valor: 'normal', etiqueta: 'Normal' },
  { valor: 'vegetariano', etiqueta: 'Vegetariano' },
];

function etiquetaMenu(tipo) {
  return tipo === 'vegetariano' ? 'Vegetariano' : 'Normal';
}

function etiquetaEstado(estado) {
  return estado === 'terminado' ? 'Terminado' : 'Vigente';
}

export function ListaConvenios({
  modo = 'docencia',
  rutaDetalleBase = '/docencia/convenios',
  mesInicial,
}) {
  const navegar = useNavigate();
  const [mes, setMes] = useState(mesInicial ?? mesActualIso());
  const [estado, setEstado] = useState('');
  const [servicioMedicoId, setServicioMedicoId] = useState('');
  const [tipoMenu, setTipoMenu] = useState('');
  const [q, setQ] = useState('');
  const [pagina, setPagina] = useState(1);

  const consultaServicios = useServiciosMedicos();
  const consulta = useConvenios({
    mes,
    estado: estado || undefined,
    servicio_medico_id: servicioMedicoId ? Number(servicioMedicoId) : undefined,
    tipo_menu: tipoMenu || undefined,
    q: q.trim() || undefined,
    pagina,
    tamano: 50,
  });

  const estadoConsulta = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos?.length,
    tituloVacio: 'Sin convenios para este mes',
    descripcionVacio:
      modo === 'docencia'
        ? 'Carga un archivo Excel o registra un nuevo convenio para este mes.'
        : 'No se encontraron convenios con los filtros seleccionados.',
  });

  const opcionesServicios = (consultaServicios.data?.elementos ?? []).map((s) => ({
    valor: String(s.id),
    etiqueta: s.nombre,
  }));

  const columnas = [
    {
      clave: 'medico_nombre',
      titulo: 'Médico',
      render: (fila) => (
        <div>
          <strong>{fila.medico.nombre_completo}</strong>
          <span className={`${estilos.subtexto} texto-leyenda`}>{fila.medico.documento}</span>
        </div>
      ),
    },
    {
      clave: 'servicio_nombre',
      titulo: 'Especialidad',
      render: (fila) => fila.servicio_medico?.nombre ?? '—',
    },
    {
      clave: 'tipo_menu',
      titulo: 'Menú',
      render: (fila) => etiquetaMenu(fila.tipo_menu),
    },
    {
      clave: 'estado',
      titulo: 'Estado',
      render: (fila) => (
        <span
          className={fila.estado === 'terminado' ? estilos.estadoTerminado : estilos.estadoVigente}
        >
          {etiquetaEstado(fila.estado)}
        </span>
      ),
    },
    {
      clave: 'cupos',
      titulo: 'Cupos / uso',
      render: (fila) =>
        fila.cupos.length > 0 ? (
          <div className={estilos.listaCompacta}>
            {fila.cupos.map((c) => (
              <span key={c.franja_id} className={`${estilos.etiquetaDato} texto-leyenda`}>
                {c.franja_nombre ?? `Franja ${c.franja_id}`}: {c.usadas}/{c.cantidad}
              </span>
            ))}
          </div>
        ) : (
          'Sin cupos'
        ),
    },
    {
      clave: 'fechas_especiales',
      titulo: 'Fechas especiales',
      render: (fila) =>
        fila.fechas_especiales.length > 0
          ? `${fila.fechas_especiales.length} (${fila.fechas_especiales
              .map((fe) => formatearFechaLarga(fe.fecha))
              .join(', ')})`
          : '—',
    },
    {
      clave: 'acciones',
      titulo: 'Acciones',
      render: (fila) => (
        <div className={estilos.accionesCelda}>
          <Link to={`${rutaDetalleBase}/${fila.id}`} className={estilos.enlaceAccion}>
            Ver detalle
          </Link>
          {modo === 'hoteleria' ? (
            <Link
              to={`/hoteleria/medicos/comidas?documento=${encodeURIComponent(fila.medico.documento)}`}
              className={estilos.enlaceAccion}
            >
              Ver comidas del médico
            </Link>
          ) : (
            <Link
              to={`/docencia/medicos/${fila.medico.id}/comidas`}
              className={estilos.enlaceAccion}
            >
              Ver comidas del médico
            </Link>
          )}
        </div>
      ),
    },
  ];

  const alCambiarFiltro = (setter) => (valor) => {
    setter(valor);
    setPagina(1);
  };

  return (
    <Seccion
      titulo={modo === 'docencia' ? 'Listado de convenios' : 'Convenios vigentes y terminados'}
    >
      {modo === 'docencia' ? (
        <div className={estilos.barraAcciones}>
          <ConPermiso codigo="convenios.cargar">
            <Boton
              tipo="Secundario"
              texto="Cargar Excel de convenios"
              alHacerClic={() => navegar('/docencia/convenios/cargar')}
            />
          </ConPermiso>
          <ConPermiso codigo="convenios.editar">
            <Boton
              tipo="Primario"
              texto="Nuevo convenio"
              alHacerClic={() => navegar('/docencia/convenios/nuevo')}
            />
          </ConPermiso>
        </div>
      ) : null}

      <div className={estilos.filtros}>
        <CampoTexto
          etiqueta="Mes"
          tipo="month"
          valor={mes}
          alCambiar={(valor) => {
            setMes(valor || mesActualIso());
            setPagina(1);
          }}
          nombre="mes"
        />
        <CampoTexto
          etiqueta="Buscar médico"
          valor={q}
          alCambiar={alCambiarFiltro(setQ)}
          placeholder="Nombre o documento"
          nombre="q"
        />
        <Selector
          etiqueta="Estado"
          valor={estado}
          alCambiar={alCambiarFiltro(setEstado)}
          opciones={OPCIONES_ESTADO}
          placeholder="Todos"
          nombre="estado"
        />
        <Selector
          etiqueta="Especialidad"
          valor={servicioMedicoId}
          alCambiar={alCambiarFiltro(setServicioMedicoId)}
          opciones={opcionesServicios}
          placeholder="Todas"
          nombre="servicio_medico_id"
        />
        <Selector
          etiqueta="Tipo de menú"
          valor={tipoMenu}
          alCambiar={alCambiarFiltro(setTipoMenu)}
          opciones={OPCIONES_MENU}
          placeholder="Todos"
          nombre="tipo_menu"
        />
      </div>

      {!estadoConsulta.listo ? (
        estadoConsulta.elemento
      ) : (
        <Tabla
          columnas={columnas}
          filas={consulta.data.elementos.map((f) => ({
            ...f,
            medico_nombre: f.medico.nombre_completo,
            servicio_nombre: f.servicio_medico?.nombre ?? '—',
          }))}
          mapearAMovil={(fila) => ({
            titulo: fila.medico.nombre_completo,
            detalle: `${fila.medico.documento} · ${fila.servicio_medico?.nombre ?? 'Sin especialidad'} · ${etiquetaMenu(fila.tipo_menu)}`,
            valor: etiquetaEstado(fila.estado),
            a: `${rutaDetalleBase}/${fila.id}`,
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
  );
}
