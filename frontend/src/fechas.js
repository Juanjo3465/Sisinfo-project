/**
 * Ajusta una fecha ISO (`AAAA-MM-DD`) al `rango` de un periodo (`{ desde, hasta }`).
 * Las consultas reutilizables que se montan en «Datos del periodo» (P8) la usan para no
 * pedir registros fuera del periodo: una fecha fuera se recorta y una vacía vuelve al
 * extremo (`'desde'` o `'hasta'`), porque sin fechas los módulos dueños usan los últimos
 * días. Sin `rango` devuelve el valor tal cual.
 */
export function fechaEnRango(valor, rango, extremo) {
  if (!rango) return valor;
  if (!valor) return extremo === 'hasta' ? rango.hasta : rango.desde;
  if (valor < rango.desde) return rango.desde;
  if (valor > rango.hasta) return rango.hasta;
  return valor;
}
