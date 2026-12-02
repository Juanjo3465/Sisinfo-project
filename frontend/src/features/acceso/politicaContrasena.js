export const REQUISITOS_CONTRASENA = [
  { id: 'longitud', texto: 'Al menos 12 caracteres', validar: (v) => v.length >= 12 },
  { id: 'mayuscula', texto: 'Al menos una letra mayúscula', validar: (v) => /[A-Z]/.test(v) },
  { id: 'minuscula', texto: 'Al menos una letra minúscula', validar: (v) => /[a-z]/.test(v) },
  { id: 'numero', texto: 'Al menos un número', validar: (v) => /\d/.test(v) },
];

export function cumplePoliticaContrasena(clave = '') {
  return REQUISITOS_CONTRASENA.every((r) => r.validar(clave));
}
