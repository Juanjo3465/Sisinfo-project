import { useState } from 'react';
import { Link, useParams } from 'react-router';
import { Pantalla } from '../../components/layout/index.js';
import {
  Boton,
  CampoTexto,
  ParesClaveValor,
  Seccion,
  Selector,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { formatearFechaLarga, formatearHora } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import {
  etiquetaEstadoConvenio,
  etiquetaOrigenComida,
  haceDiasBogotaIso,
  hoyBogotaIso,
  useComidasDeMedico,
} from './api.js';
import estilos from './ConsumosMedicos.module.css';

const OPCIONES_ORIGEN = [
  { valor: 'sistema', etiqueta: 'Sistema' },
  { valor: 'contingencia', etiqueta: 'Contingencia' },
];

export function ComidasDelMedicoPage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  const { id } = useParams();
  const esHoteleria = rolBase === 'hoteleria';
  const [desde, setDesde] = useState(haceDiasBogotaIso(30));
  const [hasta, setHasta] = useState(hoyBogotaIso());
  const [origen, setOrigen] = useState('');
  const [pagina, setPagina] = useState(1);

  const consulta = useComidasDeMedico(id, {
    desde,
    hasta,
    origen: origen || undefined,
    pagina,
    tamano: 50,
  });
  const estadoConsulta = useEstadoDeConsulta(consulta);
  const datos = consulta.data;
  const totalPaginas = datos ? Math.max(1, Math.ceil(datos.total / (datos.tamano || 50))) : 1;

  const rutaVolver = esHoteleria ? '/hoteleria/medicos/comidas' : '/docencia/convenios';
  const textoVolver = esHoteleria ? 'Comidas de médicos' : 'Convenios del mes';

  const columnas = [
    {
      clave: 'fecha',
      titulo: 'Fecha',
      render: (fila) => (
        <div>
          <strong>{formatearFechaLarga(fila.fecha)}</strong>
          <span className={`${estilos.subtexto} texto-leyenda`}>
            {fila.franja_nombre ?? `Franja #${fila.franja_id}`}
          </span>
        </div>
      ),
    },
    {
      clave: 'menu',
      titulo: 'Menú',
      render: (fila) => fila.menu_dieta_nombre ?? `Menú #${fila.menu_dieta_id}`,
    },
    {
      clave: 'origen',
      titulo: 'Origen',
      render: (fila) => etiquetaOrigenComida(fila.origen),
    },
    {
      clave: 'estado',
      titulo: 'Estado convenio',
      render: (fila) => etiquetaEstadoConvenio(fila.estado_convenio),
    },
    {
      clave: 'marcacion',
      titulo: 'Biométrico',
      render: (fila) =>
        fila.con_marcacion && fila.marcacion
          ? `Marcada (${formatearHora(fila.marcacion.marcada_en)})`
          : 'Sin marcación',
    },
    {
      clave: 'liquidable',
      titulo: 'Liquidable',
      render: (fila) => (fila.liquidable ? 'Sí' : 'No'),
    },
  ];

  if (esHoteleria) {
    columnas.push({
      clave: 'acciones',
      titulo: 'Detalle',
      render: (fila) => (
        <Link to={`/hoteleria/medicos/comidas/${fila.id}`} className={estilos.enlaceTabla}>
          Ver / editar
        </Link>
      ),
    });
  }

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaVolver}
      horario="Oculto"
      migas={[{ texto: textoVolver, a: rutaVolver }, { texto: 'Comidas del médico' }]}
      titulo="Comidas del médico"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      {!estadoConsulta.listo ? (
        estadoConsulta.elemento
      ) : (
        <div className={estilos.formulario}>
          <Seccion titulo="Médico y convenio del mes">
            <ParesClaveValor
              pares={[
                { clave: 'Nombre', valor: datos.medico?.nombre_completo ?? `Médico #${id}` },
                { clave: 'Documento', valor: datos.medico?.documento ?? '—' },
                {
                  clave: 'Convenio',
                  valor: datos.convenio
                    ? `${datos.convenio.mes} · ${datos.convenio.estado} (${datos.convenio.tipo_menu})`
                    : 'Sin convenio registrado para el mes',
                },
                {
                  clave: 'Uso de cupos',
                  valor: datos.convenio?.cupos?.length
                    ? datos.convenio.cupos
                        .map((c) => `${c.franja_nombre}: ${c.usadas}/${c.cantidad}`)
                        .join(' · ')
                    : '—',
                },
              ]}
            />
          </Seccion>

          <Seccion titulo="Historial de consumos">
            <div className={estilos.filtros}>
              <CampoTexto
                etiqueta="Desde"
                tipo="date"
                valor={desde}
                alCambiar={(v) => {
                  setDesde(v);
                  setPagina(1);
                }}
              />
              <CampoTexto
                etiqueta="Hasta"
                tipo="date"
                valor={hasta}
                alCambiar={(v) => {
                  setHasta(v);
                  setPagina(1);
                }}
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
            </div>

            {datos.elementos?.length ? (
              <>
                <Tabla
                  columnas={columnas}
                  filas={datos.elementos}
                  mapearAMovil={(f) => ({
                    titulo: `${formatearFechaLarga(f.fecha)} · ${f.franja_nombre ?? ''}`,
                    subtitulo: `${f.menu_dieta_nombre ?? ''} · ${etiquetaEstadoConvenio(f.estado_convenio)}`,
                  })}
                />
                {totalPaginas > 1 ? (
                  <div className={estilos.paginacion}>
                    <span className="texto-leyenda">
                      Página {datos.pagina ?? pagina} de {totalPaginas} ({datos.total} registros)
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
            ) : (
              <p className="texto-leyenda">
                No hay comidas registradas para este médico en el rango.
              </p>
            )}
          </Seccion>
        </div>
      )}
    </Pantalla>
  );
}
