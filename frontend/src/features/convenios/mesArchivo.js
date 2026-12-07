const MESES = {
  enero: '01',
  ene: '01',
  febrero: '02',
  feb: '02',
  marzo: '03',
  mar: '03',
  abril: '04',
  abr: '04',
  mayo: '05',
  may: '05',
  junio: '06',
  jun: '06',
  julio: '07',
  jul: '07',
  agosto: '08',
  ago: '08',
  septiembre: '09',
  setiembre: '09',
  sept: '09',
  sep: '09',
  octubre: '10',
  oct: '10',
  noviembre: '11',
  nov: '11',
  diciembre: '12',
  dic: '12',
};

const RE_NOMBRE_ANIO = new RegExp(
  `(?<![a-z])(${Object.keys(MESES)
    .sort((a, b) => b.length - a.length)
    .join('|')})(?:\\s*(?:de|del)?\\s*|[-_/]+)(20\\d{2})(?!\\d)`
);

const RE_ISO = /(?<!\d)(20\d{2})[-_/](\d{1,2})(?![-_/\d])/;
const RE_MM_AAAA = /(?<!\d[-_/])(?<!\d)(\d{1,2})[-_/](20\d{2})(?!\d)/;

/**
 * Sugiere `AAAA-MM` a partir del nombre de archivo de Docencia [SUP S-04].
 * Ej.: «Listado de Alimentación JUNIO 2026 (Actualizado 30052026).xlsx» -> «2026-06».
 */
export function deducirMesDesdeNombreArchivo(nombreArchivo) {
  if (!nombreArchivo || typeof nombreArchivo !== 'string') return '';
  const normalizado = nombreArchivo
    .normalize('NFKD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();

  const matchNombre = normalizado.match(RE_NOMBRE_ANIO);
  if (matchNombre) {
    return `${matchNombre[2]}-${MESES[matchNombre[1]]}`;
  }
  const matchIso = normalizado.match(RE_ISO);
  if (matchIso) {
    const mesNum = Number(matchIso[2]);
    if (mesNum >= 1 && mesNum <= 12) {
      return `${matchIso[1]}-${String(mesNum).padStart(2, '0')}`;
    }
  }
  const matchMmAaaa = normalizado.match(RE_MM_AAAA);
  if (matchMmAaaa) {
    const mesNum = Number(matchMmAaaa[1]);
    if (mesNum >= 1 && mesNum <= 12) {
      return `${matchMmAaaa[2]}-${String(mesNum).padStart(2, '0')}`;
    }
  }
  return '';
}
