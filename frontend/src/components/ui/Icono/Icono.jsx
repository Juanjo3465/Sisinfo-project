const RUTAS_ICONOS = {
  advertencia: (
    <>
      <path
        d="M12 2.7998L22.6 21.1998H1.4L12 2.7998Z"
        fill="var(--estado-oro)"
        strokeWidth="1.6"
        strokeLinejoin="round"
        stroke="var(--texto-sobre-oro)"
      />
      <path
        d="M13 9.6001C13 9.04781 12.5523 8.6001 12 8.6001C11.4477 8.6001 11 9.04781 11 9.6001V14.6001C11 15.1524 11.4477 15.6001 12 15.6001C12.5523 15.6001 13 15.1524 13 14.6001V9.6001Z"
        fill="var(--texto-sobre-oro)"
      />
      <path
        d="M12 19.4C12.6627 19.4 13.2 18.8627 13.2 18.2C13.2 17.5373 12.6627 17 12 17C11.3373 17 10.8 17.5373 10.8 18.2C10.8 18.8627 11.3373 19.4 12 19.4Z"
        fill="var(--texto-sobre-oro)"
      />
    </>
  ),
  error: (
    <>
      <path
        d="M12 22.5C17.799 22.5 22.5 17.799 22.5 12C22.5 6.20101 17.799 1.5 12 1.5C6.20101 1.5 1.5 6.20101 1.5 12C1.5 17.799 6.20101 22.5 12 22.5Z"
        fill="var(--estado-rojo)"
      />
      <path
        d="M8.2 8.2002L15.8 15.8002M15.8 8.2002L8.2 15.8002"
        strokeWidth="2.4"
        strokeLinecap="round"
        stroke="var(--texto-sobre-azul)"
      />
    </>
  ),
  informacion: (
    <>
      <path
        d="M12 22.5C17.799 22.5 22.5 17.799 22.5 12C22.5 6.20101 17.799 1.5 12 1.5C6.20101 1.5 1.5 6.20101 1.5 12C1.5 17.799 6.20101 22.5 12 22.5Z"
        fill="var(--accion-azul)"
      />
      <path
        d="M12 8.8C12.7732 8.8 13.4 8.1732 13.4 7.4C13.4 6.6268 12.7732 6 12 6C11.2268 6 10.6 6.6268 10.6 7.4C10.6 8.1732 11.2268 8.8 12 8.8Z"
        fill="var(--texto-sobre-azul)"
      />
      <path
        d="M13.1 11.3002C13.1 10.6927 12.6075 10.2002 12 10.2002C11.3925 10.2002 10.9 10.6927 10.9 11.3002V17.1002C10.9 17.7077 11.3925 18.2002 12 18.2002C12.6075 18.2002 13.1 17.7077 13.1 17.1002V11.3002Z"
        fill="var(--texto-sobre-azul)"
      />
    </>
  ),
  exito: (
    <>
      <path
        d="M12 22.5C17.799 22.5 22.5 17.799 22.5 12C22.5 6.20101 17.799 1.5 12 1.5C6.20101 1.5 1.5 6.20101 1.5 12C1.5 17.799 6.20101 22.5 12 22.5Z"
        fill="var(--estado-exito)"
      />
      <path
        d="M7 12.6001L10.5 16.0001L17 8.6001"
        strokeWidth="2.4"
        strokeLinecap="round"
        strokeLinejoin="round"
        stroke="var(--texto-sobre-azul)"
      />
    </>
  ),
  mensaje: (
    <>
      <path
        d="M4 3.5H20C21 3.5 21.5 4 21.5 5V15.5C21.5 16.5 21 17 20 17H10.5L5.5 21V17H4C3 17 2.5 16.5 2.5 15.5V5C2.5 4 3 3.5 4 3.5Z"
        fill="var(--accion-azul)"
      />
      <path
        d="M8 11.6C8.71797 11.6 9.3 11.018 9.3 10.3C9.3 9.58203 8.71797 9 8 9C7.28203 9 6.7 9.58203 6.7 10.3C6.7 11.018 7.28203 11.6 8 11.6Z"
        fill="var(--texto-sobre-azul)"
      />
      <path
        d="M12 11.6C12.718 11.6 13.3 11.018 13.3 10.3C13.3 9.58203 12.718 9 12 9C11.282 9 10.7 9.58203 10.7 10.3C10.7 11.018 11.282 11.6 12 11.6Z"
        fill="var(--texto-sobre-azul)"
      />
      <path
        d="M16 11.6C16.718 11.6 17.3 11.018 17.3 10.3C17.3 9.58203 16.718 9 16 9C15.282 9 14.7 9.58203 14.7 10.3C14.7 11.018 15.282 11.6 16 11.6Z"
        fill="var(--texto-sobre-azul)"
      />
    </>
  ),
  programada: (
    <>
      <path
        d="M21.5 12C21.5 17.2467 17.2467 21.5 12 21.5C6.75329 21.5 2.5 17.2467 2.5 12C2.5 6.75329 6.75329 2.5 12 2.5C17.2467 2.5 21.5 6.75329 21.5 12Z"
        strokeWidth="2"
        stroke="var(--texto-tinta-2)"
      />
      <path
        d="M12 6.7998V11.9998L15.6 14.1998"
        strokeWidth="2"
        strokeLinecap="round"
        strokeLinejoin="round"
        stroke="var(--texto-tinta-2)"
      />
    </>
  ),
  enviada: (
    <>
      <path
        d="M13 5.5H2.5C1.94772 5.5 1.5 5.94772 1.5 6.5V14.5C1.5 15.0523 1.94772 15.5 2.5 15.5H13C13.5523 15.5 14 15.0523 14 14.5V6.5C14 5.94772 13.5523 5.5 13 5.5Z"
        fill="var(--accion-azul)"
      />
      <path d="M14 8.5H18.2L22 12.3V15.5H14V8.5Z" fill="var(--accion-azul)" />
      <path
        d="M6.19999 19.7001C7.47025 19.7001 8.49999 18.6704 8.49999 17.4001C8.49999 16.1298 7.47025 15.1001 6.19999 15.1001C4.92974 15.1001 3.89999 16.1298 3.89999 17.4001C3.89999 18.6704 4.92974 19.7001 6.19999 19.7001Z"
        fill="var(--fondo-superficie)"
        strokeWidth="1.8"
        stroke="var(--accion-azul)"
      />
      <path
        d="M17.6 19.7001C18.8702 19.7001 19.9 18.6704 19.9 17.4001C19.9 16.1298 18.8702 15.1001 17.6 15.1001C16.3297 15.1001 15.3 16.1298 15.3 17.4001C15.3 18.6704 16.3297 19.7001 17.6 19.7001Z"
        fill="var(--fondo-superficie)"
        strokeWidth="1.8"
        stroke="var(--accion-azul)"
      />
    </>
  ),
  cambio: (
    <>
      <path
        d="M19.2 8.9998C18.6511 7.65316 17.7273 6.49227 16.5384 5.65492C15.3494 4.81756 13.9452 4.3389 12.4923 4.27573C11.0395 4.21256 9.59902 4.56754 8.34188 5.29855C7.08475 6.02955 6.06372 7.10588 5.39999 8.3998"
        strokeWidth="2.2"
        strokeLinecap="round"
        stroke="var(--marca-bronce)"
      />
      <path
        d="M19.6 4V9.2H14.4"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        stroke="var(--marca-bronce)"
      />
      <path
        d="M4.79999 15C5.34891 16.3466 6.27266 17.5075 7.46161 18.3449C8.65056 19.1822 10.0548 19.6609 11.5076 19.7241C12.9605 19.7872 14.401 19.4323 15.6581 18.7013C16.9152 17.9702 17.9363 16.8939 18.6 15.6"
        strokeWidth="2.2"
        strokeLinecap="round"
        stroke="var(--marca-bronce)"
      />
      <path
        d="M4.39999 19.9998V14.7998H9.59999"
        strokeWidth="2.2"
        strokeLinecap="round"
        strokeLinejoin="round"
        stroke="var(--marca-bronce)"
      />
    </>
  ),
};

function normalizarTipo(tipo = 'Informacion') {
  return String(tipo)
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase();
}

export function Icono({ tipo = 'Informacion', tamano = 24, etiqueta, className = '' }) {
  const clave = normalizarTipo(tipo);
  const contenido = RUTAS_ICONOS[clave] ?? RUTAS_ICONOS.informacion;
  const decorativo = !etiqueta;

  return (
    <svg
      width={tamano}
      height={tamano}
      viewBox="0 0 24 24"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-hidden={decorativo ? 'true' : undefined}
      role={decorativo ? undefined : 'img'}
      aria-label={decorativo ? undefined : etiqueta}
    >
      {contenido}
    </svg>
  );
}
