// Aprobación del cierre del periodo (P9, T5) [API 12], CL-08.
import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { Pantalla } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  DialogoConfirmacion,
  Seccion,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { ETIQUETA_TIPO, useAprobarPeriodo, usePeriodo } from './api.js';
import estilos from './Cierre.module.css';

export function AprobacionCierrePage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  const { id } = useParams();
  const navegar = useNavigate();
  const periodoId = Number(id);
  const consulta = usePeriodo(periodoId);
  const estado = useEstadoDeConsulta(consulta, { estaVacio: () => false });
  const periodo = consulta.data;
  const mut = useAprobarPeriodo(periodoId);
  const [dialogo, setDialogo] = useState(false);
  const [error, setError] = useState('');

  const aprobar = () => {
    setError('');
    mut.mutate(undefined, {
      onSuccess: () => navegar(`/hoteleria/periodos/${periodoId}`),
      onError: (e) => {
        setDialogo(false);
        setError(e?.message ?? 'No se pudo aprobar.');
      },
    });
  };

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual="/hoteleria/periodo"
      horario="NoAplica"
      migas={[{ texto: 'Periodo', a: `/hoteleria/periodos/${periodoId}` }]}
      destinoVolver={`/hoteleria/periodos/${periodoId}`}
      titulo="Aprobación del cierre"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      {!estado.listo ? (
        estado.elemento
      ) : (
        <>
          {error ? <Aviso tipo="Error" titulo={error} /> : null}
          <Seccion titulo={`Resumen · ${periodo.nombre}`}>
            {periodo.novedades_abiertas.total > 0 ? (
              <Aviso tipo="Atencion" titulo="Quedan novedades abiertas">
                Resuelve {periodo.novedades_abiertas.total} novedad(es) antes de aprobar:
                <ul className={estilos.listaConteo}>
                  {Object.entries(periodo.novedades_abiertas.por_tipo).map(([t, n]) => (
                    <li key={t}>
                      {ETIQUETA_TIPO[t] ?? t}: {n}
                    </li>
                  ))}
                </ul>
              </Aviso>
            ) : (
              <p className="texto-cuerpo">No hay novedades abiertas. El periodo está listo.</p>
            )}
          </Seccion>
          <Boton
            tipo="Primario"
            texto="Aprobar el cierre"
            alHacerClic={() => setDialogo(true)}
            deshabilitado={!periodo.listo_para_aprobar || mut.isPending}
          />
          <DialogoConfirmacion
            abierto={dialogo}
            titulo="Aprobar el cierre"
            mensaje="Tras aprobar, no se puede escribir nada con fecha en el periodo."
            textoConfirmar={mut.isPending ? 'Aprobando…' : 'Sí, aprobar'}
            tipoConfirmar="Primario"
            alCancelar={() => setDialogo(false)}
            alConfirmar={aprobar}
          />
        </>
      )}
    </Pantalla>
  );
}
