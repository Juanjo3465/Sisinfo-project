import { useEffect, useState } from 'react';
import { Link, useNavigate, useSearchParams } from 'react-router';
import {
  Boton,
  CampoTexto,
  Seccion,
  Selector,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { fechaEnRango } from '../../fechas.js';
import { formatearFechaLarga, formatearHora } from '../../formato.js';
import { guardarFiltrosVista, leerPreferencias } from '../../preferencias.js';
import {
  etiquetaEstadoConvenio,
  etiquetaOrigenComida,
  haceDiasBogotaIso,
  hoyBogotaIso,
  useComidasMedicos,
  useFranjasMedicosDia,
} from './api.js';
import estilos from './ConsumosMedicos.module.css';

const VISTA_PREF_ID = 'consumos_medicos_lista';

const OPCIONES_ESTADO = [
  { valor: 'dentro', etiqueta: 'Dentro del convenio' },
  { valor: 'sobre_limite', etiqueta: 'Sobre límite' },
  { valor: 'fuera_de_fecha', etiqueta: 'Fuera de fecha' },
  { valor: 'sin_convenio', etiqueta: 'Sin convenio' },
];

const OPCIONES_ORIGEN = [
  { valor: 'sistema', etiqueta: 'Sistema' },
  { valor: 'contingencia', etiqueta: 'Contingencia' },
];

const OPCIONES_SI_NO = [
  { valor: 'true', etiqueta: 'Sí' },
  { valor: 'false', etiqueta: 'No' },
];

function claseEstadoConvenio(estado) {
  if (estado === 'dentro') return estilos.estadoOk;
  if (estado === 'sin_convenio') return estilos.estadoAlerta;
  return estilos.estadoAtencion;
}

export function ConsultaComidasMedicos({
  desdeInicial,
  hastaInicial,
  clavePreferencias = VISTA_PREF_ID,
  rutaDetalleBase = '/hoteleria/medicos/comidas',
  rutaMedicoBase = '/hoteleria/medicos',
  mostrarAccionNueva = true,
  tituloSeccion = 'Comidas registradas',
  rango,
}) {
  const navegar = useNavigate();
  const [searchParams] = useSearchParams();
  const qDesdeUrl = (searchParams.get('documento') ?? searchParams.get('q') ?? '').trim();
  // `rango` (P8, «Datos del periodo»): las fechas empiezan y se quedan en el periodo.
  const rangoFijo = rango !== undefined || desdeInicial !== undefined || hastaInicial !== undefined;
  const prefsIniciales = leerPreferencias();
  const filtrosGuardados = clavePreferencias
    ? (prefsIniciales.filtrosPorVista?.[clavePreferencias] ?? {})
    : {};
  const tamanoPagina = prefsIniciales.tamanoPagina || 50;

  const [desde, setDesde] = useState(
    rango?.desde ?? desdeInicial ?? filtrosGuardados.desde ?? haceDiasBogotaIso(14)
  );
  const [hasta, setHasta] = useState(
    rango?.hasta ?? hastaInicial ?? filtrosGuardados.hasta ?? hoyBogotaIso()
  );
  const [franjaId, setFranjaId] = useState(filtrosGuardados.franjaId ?? '');
  const [estadoConvenio, setEstadoConvenio] = useState(filtrosGuardados.estadoConvenio ?? '');
  const [menuDeConvenio, setMenuDeConvenio] = useState(filtrosGuardados.menuDeConvenio ?? '');
  const [origen, setOrigen] = useState(filtrosGuardados.origen ?? '');
  const [conMarcacion, setConMarcacion] = useState(filtrosGuardados.conMarcacion ?? '');
  const [liquidable, setLiquidable] = useState(filtrosGuardados.liquidable ?? '');
  const [q, setQ] = useState(qDesdeUrl || (filtrosGuardados.q ?? ''));
  const [pagina, setPagina] = useState(1);

  useEffect(() => {
    if (!clavePreferencias) return;
    const aGuardar = {
      franjaId,
      estadoConvenio,
      menuDeConvenio,
      origen,
      conMarcacion,
      liquidable,
    };
    if (!qDesdeUrl) {
      aGuardar.q = q;
    }
    if (!rangoFijo) {
      aGuardar.desde = desde;
      aGuardar.hasta = hasta;
    }
    guardarFiltrosVista(clavePreferencias, aGuardar);
  }, [
    clavePreferencias,
    rangoFijo,
    qDesdeUrl,
    desde,
    hasta,
    franjaId,
    estadoConvenio,
    menuDeConvenio,
    origen,
    conMarcacion,
    liquidable,
    q,
  ]);

  const consultaFranjas = useFranjasMedicosDia(hasta || hoyBogotaIso());
  const opcionesFranjas = (consultaFranjas.data ?? []).map((f) => ({
    valor: String(f.id),
    etiqueta: f.nombre,
  }));

  const consulta = useComidasMedicos({
    desde,
    hasta,
    franja_id: franjaId ? Number(franjaId) : undefined,
    estado_convenio: estadoConvenio || undefined,
    menu_de_convenio: menuDeConvenio === '' ? undefined : menuDeConvenio === 'true',
    origen: origen || undefined,
    con_marcacion: conMarcacion === '' ? undefined : conMarcacion === 'true',
    liquidable: liquidable === '' ? undefined : liquidable === 'true',
    q: q.trim() || undefined,
    pagina,
    tamano: tamanoPagina,
  });

  const estadoConsulta = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos?.length,
    tituloVacio: 'Sin comidas de médicos en este rango',
    descripcionVacio: 'Ajusta los filtros o registra una nueva comida de médico.',
  });

  const columnas = [
    {
      clave: 'fecha',
      titulo: 'Fecha',
      render: (fila) => (
        <div>
          <strong>{formatearFechaLarga(fila.fecha)}</strong>
          <span className={`${estilos.subtexto} texto-leyenda`}>
            {fila.franja_nombre ?? `Franja ${fila.franja_id}`}
          </span>
        </div>
      ),
    },
    {
      clave: 'medico_nombre',
      titulo: 'Médico',
      render: (fila) => (
        <div>
          <Link to={`${rutaMedicoBase}/${fila.medico_id}/comidas`} className={estilos.enlaceTabla}>
            {fila.medico?.nombre_completo ?? `Médico #${fila.medico_id}`}
          </Link>
          <span className={`${estilos.subtexto} texto-leyenda`}>
            {fila.medico?.documento ?? ''}
          </span>
        </div>
      ),
    },
    {
      clave: 'menu',
      titulo: 'Menú',
      render: (fila) => (
        <div>
          <span>{fila.menu_dieta_nombre ?? `Menú #${fila.menu_dieta_id}`}</span>
          <span className={`${estilos.subtexto} texto-leyenda`}>
            {fila.menu_de_convenio ? 'Del convenio' : 'Digitado'} ·{' '}
            {etiquetaOrigenComida(fila.origen)}
          </span>
        </div>
      ),
    },
    {
      clave: 'estado_convenio',
      titulo: 'Convenio',
      render: (fila) =>
        fila.anulada ? (
          <span className={estilos.estadoAlerta}>Anulada</span>
        ) : (
          <span className={claseEstadoConvenio(fila.estado_convenio)}>
            {etiquetaEstadoConvenio(fila.estado_convenio)}
          </span>
        ),
    },
    {
      clave: 'marcacion',
      titulo: 'Biométrico',
      render: (fila) =>
        fila.con_marcacion && fila.marcacion ? (
          <span className={estilos.estadoOk}>
            Marcada ({formatearHora(fila.marcacion.marcada_en)})
          </span>
        ) : (
          <span className={estilos.estadoAtencion}>Sin marcación</span>
        ),
    },
    {
      clave: 'liquidable',
      titulo: 'Liquidable',
      render: (fila) => (
        <span className={fila.liquidable ? estilos.estadoOk : estilos.estadoAtencion}>
          {fila.liquidable ? 'Sí' : 'No'}
        </span>
      ),
    },
    {
      clave: 'acciones',
      titulo: 'Detalle',
      render: (fila) => (
        <Link to={`${rutaDetalleBase}/${fila.id}`} className={estilos.enlaceTabla}>
          Ver / editar
        </Link>
      ),
    },
  ];

  const datos = consulta.data;
  const totalPaginas = datos ? Math.max(1, Math.ceil(datos.total / datos.tamano)) : 1;

  return (
    <>
      {mostrarAccionNueva ? (
        <div className={estilos.barraAcciones}>
          <Boton
            tipo="Secundario"
            texto="Cargar reporte del biométrico"
            alHacerClic={() => navegar('/hoteleria/archivos/biometrico')}
          />
          <Boton
            tipo="Primario"
            texto="Nueva comida de médico"
            alHacerClic={() => navegar(`${rutaDetalleBase}/nueva`)}
          />
        </div>
      ) : null}

      <Seccion titulo={tituloSeccion}>
        <div className={estilos.filtros}>
          <CampoTexto
            etiqueta="Desde"
            tipo="date"
            valor={desde}
            min={rango?.desde}
            max={rango?.hasta}
            alCambiar={(v) => {
              setDesde(fechaEnRango(v, rango, 'desde'));
              setPagina(1);
            }}
          />
          <CampoTexto
            etiqueta="Hasta"
            tipo="date"
            valor={hasta}
            min={rango?.desde}
            max={rango?.hasta}
            alCambiar={(v) => {
              setHasta(fechaEnRango(v, rango, 'hasta'));
              setPagina(1);
            }}
          />
          <CampoTexto
            etiqueta="Buscar médico"
            placeholder="Nombre o documento"
            valor={q}
            alCambiar={(v) => {
              setQ(v);
              setPagina(1);
            }}
          />
          <Selector
            etiqueta="Franja"
            valor={franjaId}
            alCambiar={(v) => {
              setFranjaId(v);
              setPagina(1);
            }}
            opciones={opcionesFranjas}
            placeholder="Todas"
          />
          <Selector
            etiqueta="Estado convenio"
            valor={estadoConvenio}
            alCambiar={(v) => {
              setEstadoConvenio(v);
              setPagina(1);
            }}
            opciones={OPCIONES_ESTADO}
            placeholder="Todos"
          />
          <Selector
            etiqueta="Menú de convenio"
            valor={menuDeConvenio}
            alCambiar={(v) => {
              setMenuDeConvenio(v);
              setPagina(1);
            }}
            opciones={OPCIONES_SI_NO}
            placeholder="Todos"
          />
          <Selector
            etiqueta="Origen"
            valor={origen}
            alCambiar={(v) => {
              setOrigen(v);
              setPagina(1);
            }}
            opciones={OPCIONES_ORIGEN}
            placeholder="Todos"
          />
          <Selector
            etiqueta="Con marcación"
            valor={conMarcacion}
            alCambiar={(v) => {
              setConMarcacion(v);
              setPagina(1);
            }}
            opciones={OPCIONES_SI_NO}
            placeholder="Todas"
          />
          <Selector
            etiqueta="Liquidable"
            valor={liquidable}
            alCambiar={(v) => {
              setLiquidable(v);
              setPagina(1);
            }}
            opciones={OPCIONES_SI_NO}
            placeholder="Todas"
          />
        </div>

        {!estadoConsulta.listo ? (
          estadoConsulta.elemento
        ) : (
          <>
            <Tabla
              columnas={columnas}
              filas={datos.elementos}
              mapearAMovil={(f) => ({
                titulo: f.medico?.nombre_completo ?? `Médico #${f.medico_id}`,
                subtitulo: `${formatearFechaLarga(f.fecha)} · ${f.franja_nombre ?? ''} · ${etiquetaEstadoConvenio(f.estado_convenio)}`,
              })}
            />
            {totalPaginas > 1 ? (
              <div className={estilos.paginacion}>
                <span className="texto-leyenda">
                  Página {datos.pagina} de {totalPaginas} ({datos.total} registros)
                </span>
                <div className={estilos.listaCompacta}>
                  <Boton
                    tipo="Secundario"
                    texto="Anterior"
                    deshabilitado={pagina <= 1}
                    alHacerClic={() => setPagina((p) => Math.max(1, p - 1))}
                  />
                  <Boton
                    tipo="Secundario"
                    texto="Siguiente"
                    deshabilitado={pagina >= totalPaginas}
                    alHacerClic={() => setPagina((p) => Math.min(totalPaginas, p + 1))}
                  />
                </div>
              </div>
            ) : null}
          </>
        )}
      </Seccion>
    </>
  );
}
