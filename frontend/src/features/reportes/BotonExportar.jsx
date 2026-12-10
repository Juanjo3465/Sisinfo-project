import { useEffect, useId, useRef, useState } from 'react';
import { apiDescargar } from '../../api/cliente.js';
import { useTrabajo } from '../../api/ayudas.js';
import { Boton, Selector, useNotificaciones } from '../../components/ui/index.js';
import { solicitarExportacion } from './api.js';
import estilos from './Reportes.module.css';

const ETIQUETAS_FORMATO = { xlsx: 'Excel (.xlsx)', pdf: 'PDF' };

function mensajeDeError(error) {
  if (error?.esRed) return 'No se pudo exportar · revisa tu conexión e intenta de nuevo';
  if (error?.estado === 403) return 'No tienes permiso para exportar esta información';
  if (error?.estado === 503) return 'La exportación de esta lista aún no está disponible';
  return error?.message || 'No se pudo exportar';
}

/**
 * Botón común de exportación de las listas del SGDA [API 1.8], [guía P11 T4].
 *
 * - **200**: descarga el archivo en el momento.
 * - **202**: el servidor lo prepara en segundo plano (más de 5.000 filas). Se avisa
 *   que estará disponible y la pantalla sigue usable; el avance se anuncia en una
 *   región `aria-live` y, al terminar, se descarga solo de `/archivos/{id}`.
 * - El botón queda deshabilitado mientras se pide o se prepara el archivo, para no
 *   lanzar la misma exportación dos veces.
 *
 * `ruta` es la de exportación (p. ej. `/reportes/desempeno/exportar`) y `filtros`,
 * los mismos de la consulta; `null` deshabilita el botón (aún no hay qué exportar).
 */
export function BotonExportar({
  ruta,
  filtros,
  formatos = ['xlsx', 'pdf'],
  texto = 'Exportar',
  nombreArchivo = 'exportacion',
  deshabilitado = false,
  intervaloMs = 2500,
}) {
  const { notificar, notificarDescarga } = useNotificaciones();
  const idEstado = useId();
  const [formato, setFormato] = useState(formatos[0]);
  const [pidiendo, setPidiendo] = useState(false);
  const [trabajoId, setTrabajoId] = useState(null);
  const trabajo = useTrabajo(trabajoId, { intervaloMs });
  const atendido = useRef(null);

  const estadoTrabajo = trabajo.data?.estado;
  const preparando =
    Boolean(trabajoId) && estadoTrabajo !== 'terminado' && estadoTrabajo !== 'fallido';
  const ocupado = pidiendo || preparando;

  useEffect(() => {
    if (!trabajoId || atendido.current === trabajoId) return;
    const terminar = (accion) => {
      atendido.current = trabajoId;
      accion();
      setTrabajoId(null);
    };
    if (trabajo.isError) {
      terminar(() =>
        notificar({ mensaje: 'No se pudo consultar el avance de la exportación', esError: true })
      );
    } else if (estadoTrabajo === 'fallido') {
      terminar(() =>
        notificar({
          mensaje: trabajo.data?.mensaje || 'No se pudo preparar el archivo',
          esError: true,
        })
      );
    } else if (estadoTrabajo === 'terminado') {
      const archivoId = trabajo.data?.resultado?.archivo_id;
      terminar(() => {
        apiDescargar(`/archivos/${archivoId}`, `${nombreArchivo}.${formato}`)
          .then(() => notificarDescarga())
          .catch((error) => notificar({ mensaje: mensajeDeError(error), esError: true }));
      });
    }
  }, [
    trabajoId,
    estadoTrabajo,
    trabajo.isError,
    trabajo.data,
    formato,
    nombreArchivo,
    notificar,
    notificarDescarga,
  ]);

  const exportar = async () => {
    setPidiendo(true);
    try {
      const resultado = await solicitarExportacion(
        ruta,
        { ...filtros, formato },
        `${nombreArchivo}.${formato}`
      );
      if (resultado.tipo === 'trabajo') {
        atendido.current = null;
        setTrabajoId(resultado.trabajoId);
        notificar({
          mensaje:
            'Estamos preparando el archivo. Estará disponible en unos minutos; puedes seguir trabajando.',
        });
      } else {
        notificarDescarga();
      }
    } catch (error) {
      notificar({
        mensaje: mensajeDeError(error),
        esError: true,
        alHacer: error?.esRed ? exportar : undefined,
      });
    } finally {
      setPidiendo(false);
    }
  };

  const avance = trabajo.data?.avance;
  const textoEstado = pidiendo
    ? 'Exportando…'
    : preparando
      ? avance?.total
        ? `Preparando el archivo (${avance.hechas} de ${avance.total} filas)…`
        : 'Preparando el archivo…'
      : '';

  return (
    <div className={estilos.exportar}>
      {formatos.length > 1 ? (
        <Selector
          etiqueta="Formato"
          valor={formato}
          alCambiar={setFormato}
          deshabilitado={ocupado}
          opciones={formatos.map((f) => ({ valor: f, etiqueta: ETIQUETAS_FORMATO[f] ?? f }))}
          className={estilos.formato}
        />
      ) : null}
      <Boton
        tipo="Secundario"
        texto={ocupado ? 'Exportando…' : texto}
        deshabilitado={deshabilitado || ocupado || !filtros}
        alHacerClic={exportar}
        aria-describedby={idEstado}
      />
      <p
        id={idEstado}
        role="status"
        aria-live="polite"
        className={`${estilos.estadoExportar} texto-leyenda`}
      >
        {textoEstado}
      </p>
    </div>
  );
}
