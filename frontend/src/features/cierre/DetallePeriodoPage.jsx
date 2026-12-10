// Detalle del periodo con cierre y datos tardíos (P9, T5) [API 12], [API 12.1].
import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  DialogoConfirmacion,
  Seccion,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { ESTADOS_CARGA, etiquetaTipoCarga } from '../cargas/index.js';
import { TarjetaLiquidacionPeriodo } from '../liquidacion/index.js';
import { formatearFechaHora } from '../../formato.js';
import { ETIQUETA_TIPO, useCerrarPeriodo, usePeriodo } from './api.js';
import { hoyBogotaIso, usePeriodoDeFecha } from './datosPeriodo/api.js';
import { rutaDatos } from './datosPeriodo/textos.js';
import estilos from './Cierre.module.css';

const ETIQUETA_ESTADO_PERIODO = {
  abierto: 'Abierto',
  cerrando: 'Cerrando…',
  en_revision: 'En revisión',
  aprobado: 'Aprobado',
};

function nombreCarga(c) {
  return c.nombre_archivo ?? `Carga #${c.carga_id}`;
}

/**
 * Detalle del periodo [API 12]. En `/hoteleria/periodos/:id` muestra ese periodo; en
 * `/hoteleria/periodo` («Periodo actual», inicio de Hotelería) el de hoy en Bogotá.
 */
export function DetallePeriodoPage({ propsPantalla }) {
  const { id } = useParams();
  const navegar = useNavigate();
  const actual = usePeriodoDeFecha(id ? null : hoyBogotaIso());
  const periodoId = id ? Number(id) : actual.data?.id;
  const { puede } = useSesion();
  const consulta = usePeriodo(periodoId);
  const estado = useEstadoDeConsulta(consulta, { estaVacio: () => false });
  const periodo = consulta.data;
  const [dialogo, setDialogo] = useState(false);

  return (
    <Pantalla
      {...propsPantalla}
      rutaActual={id ? '/hoteleria/periodos' : '/hoteleria/periodo'}
      horario="NoAplica"
      titulo={periodo ? periodo.nombre : 'Periodo'}
      subtitulo={
        periodo ? `Estado: ${ETIQUETA_ESTADO_PERIODO[periodo.estado] ?? periodo.estado}` : undefined
      }
    >
      {!id && actual.isSuccess && !actual.data ? (
        <Aviso
          tipo="Info"
          titulo="No hay un periodo para hoy"
          detalle="Abre el periodo del mes en Periodos de liquidación."
        />
      ) : !estado.listo ? (
        estado.elemento
      ) : (
        <>
          {periodo.revision_en_curso ? (
            <Aviso tipo="Info" titulo="Revisando el periodo…">
              Hay una revisión de datos tardíos en curso. No se puede aprobar hasta que termine.
            </Aviso>
          ) : null}

          <TarjetaLiquidacionPeriodo periodoId={periodoId} />

          <Seccion titulo="Novedades abiertas">
            {periodo.novedades_abiertas.total === 0 ? (
              <p className="texto-secundario">No quedan novedades abiertas.</p>
            ) : (
              <ul className={estilos.listaConteo}>
                {Object.entries(periodo.novedades_abiertas.por_tipo).map(([tipo, n]) => (
                  <li key={tipo}>
                    {ETIQUETA_TIPO[tipo] ?? tipo}: <strong>{n}</strong>
                  </li>
                ))}
              </ul>
            )}
            <Boton
              tipo="Secundario"
              texto="Revisar novedades"
              alHacerClic={() => navegar('/hoteleria/novedades')}
            />
          </Seccion>

          <Seccion titulo="Fuentes">
            {periodo.fuentes.length === 0 ? (
              <p className="texto-secundario">Aún no hay cargas en este periodo.</p>
            ) : (
              <Tabla
                columnas={[
                  {
                    clave: 'tipo',
                    titulo: 'Fuente',
                    render: (c) => etiquetaTipoCarga(c.tipo, c.subtipo),
                  },
                  { clave: 'archivo', titulo: 'Última carga', render: nombreCarga },
                  {
                    clave: 'estado',
                    titulo: 'Estado',
                    render: (c) => ESTADOS_CARGA[c.estado] ?? c.estado,
                  },
                  {
                    clave: 'cargada_en',
                    titulo: 'Cargada el',
                    render: (c) => formatearFechaHora(c.cargada_en),
                  },
                ]}
                filas={periodo.fuentes.map((c) => ({ ...c, id: c.carga_id }))}
                mapearAMovil={(c) => ({
                  titulo: etiquetaTipoCarga(c.tipo, c.subtipo),
                  subtitulo: `${nombreCarga(c)} · ${formatearFechaHora(c.cargada_en)}`,
                })}
              />
            )}
            <Boton
              tipo="Secundario"
              texto="Ver datos del periodo"
              alHacerClic={() => navegar(rutaDatos(periodoId))}
            />
          </Seccion>

          <Seccion titulo="Datos tardíos">
            {periodo.cargas_tardias.length === 0 ? (
              <p className="texto-secundario">Sin cargas tardías en este periodo.</p>
            ) : (
              <Tabla
                columnas={[
                  { clave: 'archivo', titulo: 'Carga', render: nombreCarga },
                  {
                    clave: 'tipo',
                    titulo: 'Fuente',
                    render: (c) => etiquetaTipoCarga(c.tipo, c.subtipo),
                  },
                  { clave: 'novedades_cerradas', titulo: 'Novedades cerradas' },
                  { clave: 'novedades_nuevas', titulo: 'Novedades nuevas' },
                ]}
                filas={periodo.cargas_tardias.map((c) => ({ ...c, id: c.carga_id }))}
                mapearAMovil={(c) => ({
                  titulo: nombreCarga(c),
                  subtitulo: `${c.novedades_cerradas} cerradas · ${c.novedades_nuevas} nuevas`,
                })}
              />
            )}
            {periodo.estado === 'en_revision' ? (
              // [API 12.1]: en revisión, lo que faltó entra por las mismas cargas.
              <div className={estilos.filaAcciones}>
                {puede('cargas.biometrico') ? (
                  <Boton
                    tipo="Secundario"
                    texto="Cargar reporte del biométrico"
                    alHacerClic={() => navegar('/hoteleria/archivos/biometrico')}
                  />
                ) : null}
                {puede('cargas.contingencia_hoteleria') ? (
                  <Boton
                    tipo="Secundario"
                    texto="Cargar formato de contingencia"
                    alHacerClic={() =>
                      navegar(`/hoteleria/archivos/contingencia?periodo=${periodoId}`)
                    }
                  />
                ) : null}
              </div>
            ) : null}
          </Seccion>

          <div className={estilos.filaAcciones}>
            {periodo.estado === 'abierto' && puede('periodos.cerrar') ? (
              <Boton tipo="Primario" texto="Cerrar periodo" alHacerClic={() => setDialogo(true)} />
            ) : null}
            {periodo.estado === 'en_revision' && puede('periodos.aprobar') ? (
              <Boton
                tipo="Primario"
                texto="Aprobar el cierre"
                alHacerClic={() => navegar(`/hoteleria/periodos/${periodoId}/aprobar`)}
                deshabilitado={!periodo.listo_para_aprobar}
                notaDeshabilitado={
                  !periodo.listo_para_aprobar
                    ? 'Resuelve las novedades y espera la revisión'
                    : undefined
                }
              />
            ) : null}
          </div>

          {dialogo ? (
            <DialogoCerrar periodoId={periodoId} alCerrar={() => setDialogo(false)} />
          ) : null}
        </>
      )}
    </Pantalla>
  );
}

function DialogoCerrar({ periodoId, alCerrar }) {
  const mut = useCerrarPeriodo(periodoId);
  const [justificacion, setJustificacion] = useState('');
  const [error, setError] = useState('');

  const confirmar = () => {
    setError('');
    if (!justificacion.trim()) {
      setError('La justificación es obligatoria.');
      return;
    }
    mut.mutate(justificacion.trim(), {
      onSuccess: alCerrar,
      onError: (e) => setError(e?.message ?? 'No se pudo cerrar.'),
    });
  };

  return (
    <DialogoConfirmacion
      abierto
      titulo="Cerrar periodo"
      mensaje="El cierre lanza el cruce y deja el periodo en revisión."
      textoConfirmar={mut.isPending ? 'Cerrando…' : 'Cerrar periodo'}
      tipoConfirmar="Primario"
      alCancelar={alCerrar}
      alConfirmar={confirmar}
    >
      <div className={estilos.formulario}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        <CampoTexto
          etiqueta="Justificación"
          nombre="justificacion"
          valor={justificacion}
          alCambiar={setJustificacion}
        />
      </div>
    </DialogoConfirmacion>
  );
}
