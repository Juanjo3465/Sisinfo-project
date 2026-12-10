// Tarjeta de resumen de liquidación del periodo actual [guía P10 T5].
// Se monta dentro de `/hoteleria/periodo` (pantalla de P9); no crea una ruta propia.
import { TarjetaIndicador } from '../../components/ui/index.js';
import { formatearPesos } from '../../formato.js';
import { useLiquidacionPeriodo, usePeriodoActual } from './api.js';

function estadoDeLaTarjeta(liquidacion, periodoId) {
  if (!periodoId) {
    return {
      valor: '—',
      detalle: 'No hay un periodo abierto para hoy',
      tono: 'Neutro',
    };
  }
  if (liquidacion.isPending) {
    return { valor: '—', detalle: 'Calculando la liquidación…', tono: 'Neutro' };
  }
  if (liquidacion.isError) {
    return {
      valor: '—',
      detalle:
        liquidacion.error?.estado === 403
          ? 'No tienes permiso para ver la liquidación'
          : 'No se pudo calcular la liquidación',
      tono: 'Error',
      accion: { texto: 'Reintentar', alHacerClic: () => liquidacion.refetch?.() },
    };
  }
  const datos = liquidacion.data;
  const esFinal = datos.estado === 'final';
  const detalle = datos.pendientes
    ? 'Actualizando cálculos…'
    : `${esFinal ? 'Final' : 'Provisional'} · ${datos.registros} registros`;
  return {
    valor: formatearPesos(datos.total),
    detalle,
    tono: datos.pendientes ? 'Atencion' : esFinal ? 'Exito' : 'Neutro',
    accion: {
      texto: 'Ver liquidación',
      a: `/hoteleria/periodos/${periodoId}/liquidacion`,
    },
  };
}

/**
 * Resumen reutilizable del periodo actual. Acepta `periodo` (objeto de `GET /periodos`),
 * `periodoId` o, sin ninguno, resuelve el periodo que contiene la fecha de hoy.
 */
export function TarjetaLiquidacionPeriodo({
  periodo,
  periodoId,
  titulo = 'Liquidación del periodo',
  className = '',
}) {
  const resolverPeriodo = !periodo && !periodoId;
  const consultaPeriodo = usePeriodoActual(resolverPeriodo);
  const periodoResuelto = periodo ?? consultaPeriodo.data ?? null;
  const id = periodoId ?? periodoResuelto?.id;

  const liquidacion = useLiquidacionPeriodo(id);
  const estado = estadoDeLaTarjeta(liquidacion, id);

  return (
    <TarjetaIndicador
      titulo={titulo}
      valor={estado.valor}
      detalle={estado.detalle}
      tono={estado.tono}
      accion={estado.accion}
      className={className}
    />
  );
}
