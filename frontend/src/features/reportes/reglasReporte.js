// Reglas de presentación de los reportes (sin componentes) [API 14].

export const suma = (mapa) => Object.values(mapa ?? {}).reduce((t, n) => t + n, 0);

// --- Reglas de «vacío» (un periodo sin datos) -------------------------------------------

export function desempenoVacio(d) {
  return (
    !d?.dietas_por_especialidad?.length &&
    !d?.envios?.length &&
    !d?.oportunidad_peticiones?.registradas &&
    !d?.peticiones_por_servicio_y_producto?.length &&
    !suma(d?.novedades_por_tipo) &&
    !suma(d?.contingencias_por_tipo) &&
    !suma(d?.entregas_fallidas) &&
    !suma(d?.comidas_medicos)
  );
}

export const consumoVacio = (d) => !d?.totales_diarios?.length;
export const presupuestoVacio = (d) => !d?.contrato;

/** Nombre de la franja (el reporte de consumo trae solo `franja_id`); `null` son los adicionales. */
export function nombreFranja(franjas, id) {
  if (id === null || id === undefined) return 'Adicionales';
  return franjas?.get(id) ?? `Franja ${id}`;
}

// Tope del rango [API 14]: 366 días (S-46). El servidor también lo valida (400).
export const TOPE_DIAS_RANGO = 366;

function diasEntre(desde, hasta) {
  const ms = Date.parse(`${hasta}T00:00:00Z`) - Date.parse(`${desde}T00:00:00Z`);
  return Math.round(ms / 86_400_000) + 1;
}

/** Errores del rango antes de pedirlo; el servidor responde lo mismo con 400. */
export function validarRango(desde, hasta) {
  const errores = {};
  if (!desde) errores.desde = 'Elige la fecha inicial.';
  if (!hasta) errores.hasta = 'Elige la fecha final.';
  if (desde && hasta) {
    if (desde > hasta) errores.hasta = 'La fecha final no puede ser anterior a la inicial.';
    else if (diasEntre(desde, hasta) > TOPE_DIAS_RANGO)
      errores.hasta = `El rango no puede pasar de ${TOPE_DIAS_RANGO} días.`;
  }
  return errores;
}
