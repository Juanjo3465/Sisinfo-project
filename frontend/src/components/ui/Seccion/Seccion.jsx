import estilos from './Seccion.module.css';

export function Seccion({ titulo, descripcion, children, className = '' }) {
  return (
    <section className={`${estilos.seccion} ${className}`.trim()}>
      {titulo ? <h2 className={`${estilos.titulo} texto-titulo`}>{titulo}</h2> : null}
      {descripcion ? (
        <p className={`${estilos.descripcion} texto-secundario`}>{descripcion}</p>
      ) : null}
      {children}
    </section>
  );
}

export function ParesClaveValor({ pares = [], className = '' }) {
  return (
    <dl className={`${estilos.lista} ${className}`.trim()}>
      {pares.map((par) => (
        <div key={par.clave} className={estilos.par}>
          <dt className={`${estilos.clave} texto-etiqueta`}>{par.clave}</dt>
          <dd className={`${estilos.valor} texto-cuerpo`}>{par.valor}</dd>
        </div>
      ))}
    </dl>
  );
}
