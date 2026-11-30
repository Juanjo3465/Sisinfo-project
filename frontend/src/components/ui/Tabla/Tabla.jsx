import { Fragment, useState } from 'react';
import { Boton } from '../Boton/Boton.jsx';
import { FilaLista } from '../FilaLista/FilaLista.jsx';
import estilos from './Tabla.module.css';

const TAMANOS_PAGINA = [25, 50, 100];

function FilasRecursivas({ filas, columnas, nivel = 0, expandidas, alternar }) {
  const claseNivel =
    nivel === 1 ? estilos.nivel1 : nivel >= 2 ? estilos.nivel2 : '';

  return filas.map((fila) => {
    const tieneHijos = Array.isArray(fila.hijos) && fila.hijos.length > 0;
    const abierta = Boolean(expandidas[fila.id]);
    const claseResaltado =
      fila.resaltado === 'oro'
        ? estilos.resaltadoOro
        : fila.resaltado === 'azul'
          ? estilos.resaltadoAzul
          : '';

    return (
      <Fragment key={fila.id}>
        <tr className={`${estilos.fila} ${claseResaltado} ${claseNivel}`.trim()}>
          {columnas.map((col, idx) => (
            <td key={col.clave} className={`${estilos.celda} texto-dato`}>
              <div className={estilos.celdaContenido}>
                {idx === 0 && tieneHijos ? (
                  <button
                    type="button"
                    aria-expanded={abierta}
                    aria-label={`${abierta ? 'Contraer' : 'Expandir'} ${fila[col.clave]}`}
                    onClick={() => alternar(fila.id)}
                    className={estilos.desplegador}
                  >
                    {abierta ? '▾' : '▸'}
                  </button>
                ) : null}
                <span>{col.render ? col.render(fila) : fila[col.clave]}</span>
              </div>
            </td>
          ))}
        </tr>
        {tieneHijos && abierta ? (
          <FilasRecursivas
            filas={fila.hijos}
            columnas={columnas}
            nivel={nivel + 1}
            expandidas={expandidas}
            alternar={alternar}
          />
        ) : null}
      </Fragment>
    );
  });
}

export function Tabla({
  columnas = [],
  filas = [],
  paginacion,
  alCambiarPagina,
  alCambiarTamano,
  mapearAMovil,
  className = '',
}) {
  const [expandidas, setExpandidas] = useState({});

  const alternar = (id) => setExpandidas((prev) => ({ ...prev, [id]: !prev[id] }));

  return (
    <div className={`${estilos.contenedor} ${className}`.trim()}>
      <div className={estilos.escritorio}>
        <table className={estilos.tabla}>
          <thead>
            <tr>
              {columnas.map((col) => (
                <th key={col.clave} scope="col" className={`${estilos.encabezado} texto-etiqueta`}>
                  {col.titulo}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            <FilasRecursivas
              filas={filas}
              columnas={columnas}
              expandidas={expandidas}
              alternar={alternar}
            />
          </tbody>
        </table>
      </div>

      <div className={estilos.movil}>
        {filas.map((fila) => {
          const propsMovil = mapearAMovil
            ? mapearAMovil(fila)
            : {
                titulo: fila[columnas[0]?.clave],
                detalle: columnas[1] ? fila[columnas[1].clave] : undefined,
                valor: columnas[2] ? fila[columnas[2].clave] : undefined,
              };
          return <FilaLista key={fila.id} {...propsMovil} />;
        })}
      </div>

      {paginacion ? (
        <div className={estilos.paginacion}>
          <div className={estilos.controlesPagina}>
            <Boton
              tipo="Secundario"
              texto="Anterior"
              deshabilitado={paginacion.pagina <= 1}
              alHacerClic={() => alCambiarPagina?.(paginacion.pagina - 1)}
            />
            <span className="texto-secundario">
              Página {paginacion.pagina} de {paginacion.totalPaginas}
            </span>
            <Boton
              tipo="Secundario"
              texto="Siguiente"
              deshabilitado={paginacion.pagina >= paginacion.totalPaginas}
              alHacerClic={() => alCambiarPagina?.(paginacion.pagina + 1)}
            />
          </div>
          {alCambiarTamano ? (
            <label className={`${estilos.tamano} texto-secundario`}>
              <span>Filas por página</span>
              <select
                value={paginacion.tamano ?? 25}
                onChange={(e) => alCambiarTamano(Number(e.target.value))}
                className={estilos.selector}
              >
                {TAMANOS_PAGINA.map((n) => (
                  <option key={n} value={n}>
                    {n}
                  </option>
                ))}
              </select>
            </label>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
