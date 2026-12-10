import { useNavigate, useParams } from 'react-router';
import {
  AccionEnLinea,
  ParesClaveValor,
  Seccion,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { formatearFechaCorta, formatearFechaHora } from '../../formato.js';
import { useFranjasPacientes, useVersion } from './api.js';
import { PantallaProgramacion } from './PantallaProgramacion.jsx';
import { ESTADOS_VERSION } from './textos.js';
import estilos from './Programacion.module.css';

function siHay(valor, formato = (v) => v) {
  return valor ? formato(valor) : '—';
}

export function VersionPublicada({ versionId }) {
  const consulta = useVersion(versionId);
  const franjas = useFranjasPacientes(consulta.data?.fecha);
  const estado = useEstadoDeConsulta(consulta, {
    tituloNoEncontrado: 'Versión no encontrada',
    detalleNoEncontrado: 'La versión no existe o ya no está disponible.',
  });
  if (!estado.listo) return estado.elemento;
  const version = consulta.data;
  const franja = (franjas.data ?? []).find((f) => f.id === version.franja_id);
  return (
    <>
      <Seccion titulo={`Versión ${version.numero}`}>
        <ParesClaveValor
          pares={[
            { clave: 'Fecha', valor: formatearFechaCorta(version.fecha) },
            { clave: 'Franja', valor: franja?.nombre ?? `Franja ${version.franja_id}` },
            { clave: 'Estado', valor: ESTADOS_VERSION[version.estado] ?? version.estado },
            { clave: 'Tardía', valor: version.tardia ? 'Sí' : 'No' },
            { clave: 'Publicada', valor: siHay(version.publicada_en, formatearFechaHora) },
            { clave: 'Definitiva', valor: siHay(version.definitiva_en, formatearFechaHora) },
            {
              clave: 'Vista por la cocina',
              valor: siHay(version.vista_por_cocina_en, formatearFechaHora),
            },
            ...(version.retirada_en
              ? [
                  { clave: 'Retirada', valor: formatearFechaHora(version.retirada_en) },
                  { clave: 'Motivo del retiro', valor: siHay(version.motivo_retiro) },
                ]
              : []),
            { clave: 'Dietas', valor: version.dietas },
            { clave: 'Pacientes nuevos', valor: version.cambios.ingreso ?? 0 },
            { clave: 'Cambios de dieta', valor: version.cambios.cambio ?? 0 },
          ]}
        />
      </Seccion>
      <Seccion titulo="Secciones">
        <Tabla
          columnas={[
            { clave: 'codigo', titulo: 'Código' },
            { clave: 'nombre', titulo: 'Sección' },
            { clave: 'dietas', titulo: 'Dietas' },
          ]}
          filas={version.secciones}
          mapearAMovil={(fila) => ({
            titulo: `${fila.codigo} · ${fila.nombre}`,
            valor: fila.dietas,
          })}
        />
      </Seccion>
      {version.cargas.length ? (
        <Seccion titulo="Listas incluidas">
          <ul className={estilos.lista}>
            {version.cargas.map((cargaId) => (
              <li key={cargaId} className={estilos.fila}>
                <AccionEnLinea texto={`Carga ${cargaId}`} a={`/nutricion/cargas/${cargaId}`} />
              </li>
            ))}
          </ul>
        </Seccion>
      ) : null}
    </>
  );
}

export function VersionPublicadaPage({ propsPantalla }) {
  const { id } = useParams();
  const navegar = useNavigate();
  return (
    <PantallaProgramacion
      propsPantalla={propsPantalla}
      titulo="Versión publicada"
      alVolver={() => navegar(-1)}
    >
      <VersionPublicada versionId={id} />
    </PantallaProgramacion>
  );
}
