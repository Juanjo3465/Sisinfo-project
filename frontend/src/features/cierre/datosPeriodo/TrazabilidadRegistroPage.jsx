import { Link, useParams } from 'react-router';
import { Pantalla } from '../../../components/layout/index.js';
import {
  Boton,
  ParesClaveValor,
  Seccion,
  useEstadoDeConsulta,
  useNotificaciones,
} from '../../../components/ui/index.js';
import { formatearFechaCorta, formatearFechaHora } from '../../../formato.js';
import { TIPOS_CARGA, descargarArchivo } from '../../cargas/index.js';
import { Campana } from '../../inicio/index.js';
import { useTrazabilidad } from './api.js';
import {
  ACCIONES_AJUSTE,
  CODIGOS_CONTINGENCIA,
  ESTADOS_NOVEDAD,
  descripcionPeriodo,
  hayRutaHoteleria,
  nombreFuente,
  rutaDatos,
} from './textos.js';
import estilos from './DatosPeriodo.module.css';

const RUTAS_REGISTRO = {
  programacion: (id) => `/hoteleria/dietas/${id}`,
  peticiones: (id) => `/hoteleria/peticiones/${id}`,
  envios: (id) => `/hoteleria/envios/${id}`,
  comidas: (id) => `/hoteleria/medicos/comidas/${id}`,
};

function valor(dato) {
  if (dato === null || dato === undefined || dato === '') return '—';
  if (typeof dato === 'object') return dato.nombre ?? dato.codigo ?? `#${dato.id}`;
  return String(dato);
}

function nombreUsuario(usuarios, id) {
  if (id === null || id === undefined) return '—';
  return usuarios.find((u) => u.id === id)?.nombre ?? `Usuario #${id}`;
}

function tipoDeCarga(carga) {
  const tipo = TIPOS_CARGA[carga.tipo]?.etiqueta ?? carga.tipo;
  return carga.subtipo ? `${tipo} ${CODIGOS_CONTINGENCIA[carga.subtipo] ?? carga.subtipo}` : tipo;
}

/** De dónde salió el registro: su `origen` si lo trae (envíos, comidas); si no, la carga. */
function origenDe(traza) {
  const r = traza.registro;
  if (r.origen === 'contingencia' || traza.cargas.some((c) => c.tipo === 'contingencia')) {
    return 'Contingencia';
  }
  if (traza.cargas.length) return 'Carga de archivo';
  return 'Sistema';
}

function paresDelRegistro(traza) {
  const r = traza.registro;
  return [
    { clave: 'Fuente', valor: nombreFuente(traza.fuente) },
    { clave: 'Registro', valor: `#${r.id}` },
    { clave: 'Fecha', valor: formatearFechaCorta(r.fecha) },
    ...(r.franja || r.franja_nombre
      ? [{ clave: 'Franja', valor: valor(r.franja ?? r.franja_nombre) }]
      : []),
    ...(r.paciente ? [{ clave: 'Paciente', valor: valor(r.paciente) }] : []),
    ...(r.seccion ? [{ clave: 'Sección', valor: valor(r.seccion) }] : []),
    ...(r.medico ? [{ clave: 'Médico', valor: r.medico.nombre_completo ?? valor(r.medico) }] : []),
    ...(r.dieta ? [{ clave: 'Dieta', valor: valor(r.dieta) }] : []),
    ...(r.estado ? [{ clave: 'Estado', valor: valor(r.estado) }] : []),
    { clave: 'Origen', valor: origenDe(traza) },
  ];
}

function CargasDeOrigen({ cargas }) {
  const { notificar, notificarDescarga } = useNotificaciones();
  if (!cargas.length) {
    return (
      <Seccion
        titulo="Carga de origen"
        descripcion="El registro se creó en el sistema; no viene de un archivo."
      />
    );
  }
  const descargar = async (archivo) => {
    try {
      await descargarArchivo(archivo.id, archivo.nombre);
      notificarDescarga();
    } catch (error) {
      notificar({ esError: true, mensaje: error?.message ?? 'No se pudo descargar el archivo' });
    }
  };
  return (
    <Seccion titulo="Carga de origen">
      <ul className={estilos.lista}>
        {cargas.map((carga) => (
          <li key={carga.id} className={estilos.elemento}>
            <ParesClaveValor
              pares={[
                { clave: 'Tipo', valor: tipoDeCarga(carga) },
                { clave: 'Archivo', valor: carga.archivo?.nombre ?? '—' },
                ...(carga.numero_fila ? [{ clave: 'Fila', valor: carga.numero_fila }] : []),
                ...(carga.fecha_servicio
                  ? [
                      {
                        clave: 'Fecha del servicio',
                        valor: formatearFechaCorta(carga.fecha_servicio),
                      },
                    ]
                  : []),
                { clave: 'Cargada por', valor: valor(carga.cargada_por) },
                { clave: 'Cargada el', valor: formatearFechaHora(carga.cargada_en) },
                { clave: 'Carga tardía', valor: carga.tardia ? 'Sí' : 'No' },
              ]}
            />
            <div className={estilos.acciones}>
              {carga.archivo ? (
                <Boton
                  tipo="Secundario"
                  texto="Descargar archivo"
                  alHacerClic={() => descargar(carga.archivo)}
                />
              ) : null}
              <Link className={estilos.enlace} to={`/hoteleria/cargas/${carga.id}`}>
                Ver carga #{carga.id}
              </Link>
            </div>
          </li>
        ))}
      </ul>
    </Seccion>
  );
}

function VersionYMarca({ traza }) {
  const { version, marca, usuarios } = traza;
  if (!version?.id && !marca) return null;
  return (
    <Seccion titulo="Versión y marca">
      <ParesClaveValor
        pares={[
          ...(version?.id
            ? [
                { clave: 'Versión publicada', valor: `N.º ${version.numero}` },
                { clave: 'Publicada por', valor: nombreUsuario(usuarios, version.publicada_por) },
                { clave: 'Publicada el', valor: formatearFechaHora(version.publicada_en) },
                { clave: 'Versión tardía', valor: version.tardia ? 'Sí' : 'No' },
              ]
            : []),
          ...(marca
            ? [
                { clave: 'Marca', valor: valor(marca.estado) },
                { clave: 'Marcada por', valor: nombreUsuario(usuarios, marca.por) },
                { clave: 'Marcada el', valor: formatearFechaHora(marca.en) },
                { clave: 'Justificación', valor: valor(marca.justificacion) },
              ]
            : []),
        ]}
      />
    </Seccion>
  );
}

function EnvioYMarcacion({ traza }) {
  const { envio, marcacion, comida_medico_id: comidaId } = traza;
  if (!envio && !marcacion && !comidaId) return null;
  return (
    <Seccion titulo={envio ? 'Envío' : 'Marcación del biométrico'}>
      {envio ? (
        <div className={estilos.acciones}>
          <ParesClaveValor pares={[{ clave: 'Envío', valor: `#${envio.id}` }]} />
          <Link className={estilos.enlace} to={`/hoteleria/envios/${envio.id}`}>
            Ver detalle del envío
          </Link>
        </div>
      ) : null}
      {marcacion ? (
        <ParesClaveValor
          pares={[
            { clave: 'Marcación', valor: `#${marcacion.id}` },
            { clave: 'Marcada el', valor: formatearFechaHora(marcacion.marcada_en) },
          ]}
        />
      ) : null}
      {comidaId ? (
        <Link className={estilos.enlace} to={`/hoteleria/medicos/comidas/${comidaId}`}>
          Ver comida enlazada #{comidaId}
        </Link>
      ) : null}
    </Seccion>
  );
}

function NovedadesYAjustes({ traza }) {
  const { novedades, ajustes, usuarios } = traza;
  if (!novedades.length && !ajustes.length) {
    return <Seccion titulo="Novedades y ajustes" descripcion="Sin novedades ni ajustes." />;
  }
  return (
    <Seccion titulo="Novedades y ajustes">
      <ul className={estilos.lista}>
        {novedades.map((n) => (
          <li key={`n${n.id}`} className={estilos.elemento}>
            <ParesClaveValor
              pares={[
                { clave: 'Novedad', valor: n.que_paso },
                { clave: 'Estado', valor: ESTADOS_NOVEDAD[n.estado] ?? n.estado },
                ...(n.resuelta_por
                  ? [{ clave: 'Resuelta por', valor: nombreUsuario(usuarios, n.resuelta_por) }]
                  : []),
              ]}
            />
          </li>
        ))}
        {ajustes.map((a) => (
          <li key={`a${a.id}`} className={estilos.elemento}>
            <ParesClaveValor
              pares={[
                { clave: 'Ajuste', valor: ACCIONES_AJUSTE[a.accion] ?? a.accion },
                { clave: 'Observación', valor: valor(a.observacion) },
                { clave: 'Registrado por', valor: nombreUsuario(usuarios, a.registrado_por) },
                { clave: 'Registrado el', valor: formatearFechaHora(a.registrado_en) },
              ]}
            />
            {hayRutaHoteleria('/hoteleria/ajustes/:id') ? (
              <Link className={estilos.enlace} to={`/hoteleria/ajustes/${a.id}`}>
                Ver ajuste #{a.id}
              </Link>
            ) : null}
          </li>
        ))}
      </ul>
    </Seccion>
  );
}

export function TrazabilidadRegistroPage({ propsPantalla }) {
  const { id, fuente, registroId } = useParams();
  const consulta = useTrazabilidad(id, fuente, registroId);
  const estado = useEstadoDeConsulta(consulta, {
    tituloNoEncontrado: 'Registro no encontrado',
    detalleNoEncontrado: 'El registro no existe o no pertenece a este periodo.',
  });
  const traza = estado.listo ? consulta.data : null;
  const rutaRegistro = RUTAS_REGISTRO[fuente];

  return (
    <Pantalla
      {...propsPantalla}
      slotCampana={<Campana rolBase={propsPantalla.rolBase} />}
      horario="NoAplica"
      migas={[
        { texto: 'Periodos de liquidación', a: '/hoteleria/periodos' },
        { texto: 'Datos del periodo', a: `${rutaDatos(id)}?fuente=${fuente}` },
        { texto: 'Trazabilidad del registro' },
      ]}
      titulo="Trazabilidad del registro"
      subtitulo={traza ? descripcionPeriodo(traza.periodo) : undefined}
    >
      {!traza ? (
        estado.elemento
      ) : (
        <>
          <Seccion titulo={nombreFuente(fuente)}>
            <ParesClaveValor pares={paresDelRegistro(traza)} />
            {rutaRegistro ? (
              <Link className={estilos.enlace} to={rutaRegistro(traza.registro.id)}>
                Ver el registro completo
              </Link>
            ) : null}
          </Seccion>
          <CargasDeOrigen cargas={traza.cargas} />
          <VersionYMarca traza={traza} />
          <EnvioYMarcacion traza={traza} />
          <NovedadesYAjustes traza={traza} />
        </>
      )}
    </Pantalla>
  );
}
