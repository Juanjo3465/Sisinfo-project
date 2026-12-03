export const REQUISITOS_CONTRASENA = [
  {
    id: 'longitud',
    texto: 'Entre 12 y 128 caracteres',
    validar: (v) => v.length >= 12 && v.length <= 128,
  },
  { id: 'mayuscula', texto: 'Al menos una letra mayúscula', validar: (v) => /[A-Z]/.test(v) },
  { id: 'minuscula', texto: 'Al menos una letra minúscula', validar: (v) => /[a-z]/.test(v) },
  { id: 'numero', texto: 'Al menos un número', validar: (v) => /[0-9]/.test(v) },
];

export function cumplePoliticaContrasena(clave = '') {
  return REQUISITOS_CONTRASENA.every((r) => r.validar(clave));
}
