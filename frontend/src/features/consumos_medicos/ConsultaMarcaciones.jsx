import { useState } from 'react';
import { Link } from 'react-router';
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
import { haceDiasBogotaIso, hoyBogotaIso, useMarcaciones } from './api.js';
import estilos from './ConsumosMedicos.module.css';

const OPCIONES_CON_COMIDA = [
  { valor: 'true', etiqueta: 'Con comida enlazada' },
  { valor: 'false', etiqueta: 'Sin comida enlazada' },
];

export function ConsultaMarcaciones({
  desdeInicial,
  hastaInicial,
  tituloSeccion = 'Marcaciones del biométrico',
  rango,
  rutaDetalle,
}) {
  // `rango` (P8, «Datos del periodo»): las fechas empiezan y se quedan en el periodo.
  // `rutaDetalle(id)`: enlace a la Trazabilidad de cada marcación.
  const [desde, setDesde] = useState(rango?.desde ?? desdeInicial ?? haceDiasBogotaIso(14));
  const [hasta, setHasta] = useState(rango?.hasta ?? hastaInicial ?? hoyBogotaIso());
  const [conComida, setConComida] = useState('');
  const [q, setQ] = useState('');
  const [pagina, setPagina] = useState(1);

  const consulta = useMarcaciones({
    desde,
    hasta,
    con_comida: conComida === '' ? undefined : conComida === 'true',
    q: q.trim() || undefined,
    pagina,
    tamano: 50,
  });

  const estadoConsulta = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos?.length,
    tituloVacio: 'Sin marcaciones en este rango',
    descripcionVacio: 'Sube el reporte del biométrico o amplía el rango de fechas.',
  });

  const columnas = [
    {
      clave: 'fecha',
      titulo: 'Fecha y hora',
      render: (fila) => (
        <div>
          <strong>{formatearFechaLarga(fila.fecha)}</strong>
          <span className={`${estilos.subtexto} texto-leyenda`}>
            {formatearHora(fila.marcada_en)}
          </span>
        </div>
      ),
    },
    {
      clave: 'medico_nombre',
      titulo: 'Médico',
      render: (fila) => (
        <div>
          <strong>{fila.medico?.nombre_completo ?? `Médico #${fila.medico_id}`}</strong>
          <span className={`${estilos.subtexto} texto-leyenda`}>
            {fila.medico?.documento ?? ''}
          </span>
        </div>
      ),
    },
    {
      clave: 'franja',
      titulo: 'Franja',
      render: (fila) =>
        fila.franja_nombre ? (
          <span>{fila.franja_nombre}</span>
        ) : (
          <span className={estilos.estadoAtencion}>Fuera de franja</span>
        ),
    },
    {
      clave: 'comida',
      titulo: 'Cruce con comida',
      render: (fila) =>
        fila.con_comida && fila.comida_medico_id ? (
          <Link
            to={`/hoteleria/medicos/comidas/${fila.comida_medico_id}`}
            className={estilos.enlaceTabla}
          >
            Enlazada (#{fila.comida_medico_id})
          </Link>
        ) : (
          <span className={estilos.estadoAtencion}>Sin comida</span>
        ),
    },
    ...(rutaDetalle
      ? [
          {
            clave: 'trazabilidad',
            titulo: 'Trazabilidad',
            render: (fila) => (
              <Link to={rutaDetalle(fila.id)} className={estilos.enlaceTabla}>
                Ver marcación #{fila.id}
              </Link>
            ),
          },
        ]
      : []),
  ];

  const datos = consulta.data;
  const totalPaginas = datos ? Math.max(1, Math.ceil(datos.total / datos.tamano)) : 1;

  return (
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
          etiqueta="Cruce"
          valor={conComida}
          alCambiar={(v) => {
            setConComida(v);
            setPagina(1);
          }}
          opciones={OPCIONES_CON_COMIDA}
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
              subtitulo: `${formatearFechaLarga(f.fecha)} ${formatearHora(f.marcada_en)} · ${f.franja_nombre ?? 'Fuera de franja'}`,
              ...(rutaDetalle ? { a: rutaDetalle(f.id) } : {}),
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
  );
}
