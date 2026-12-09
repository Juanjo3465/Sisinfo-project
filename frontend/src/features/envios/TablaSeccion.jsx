import { Boton, Tabla } from '../../components/ui/index.js';
import { etiquetaEstadoElemento, filasDeSeccion } from './despacho.js';

/**
 * Tabla de una sección del «Por despachar» [PROTO p5/por-despachar.md]. La selección es
 * para el envío elemento a elemento; «Nada vía oral» se muestra con NVO y no se puede marcar.
 */
export function TablaSeccion({
  dietas,
  seleccion,
  alAlternar,
  alMarcar,
  deshabilitado = false,
  alConfirmarSeccion,
}) {
  const filas = filasDeSeccion(dietas);
  const columnas = [
    {
      clave: 'seleccion',
      titulo: 'Elegir',
      render: (f) =>
        f.pendiente && !f.nvo ? (
          <input
            type="checkbox"
            aria-label={`Elegir ${f.elemento} de ${f.paciente}`}
            checked={seleccion.has(f.clave)}
            disabled={deshabilitado}
            onChange={() => alAlternar(f.clase, f.id)}
          />
        ) : null,
    },
    { clave: 'prioridad', titulo: 'Prioridad', render: (f) => f.prioridad },
    {
      clave: 'paciente',
      titulo: 'Paciente',
      render: (f) => (
        <>
          <strong>{f.paciente}</strong>
          <span className="texto-leyenda">{f.cama}</span>
        </>
      ),
    },
    {
      clave: 'elemento',
      titulo: 'Elemento',
      render: (f) => (
        <>
          {f.elemento}
          {f.nvo ? <span className="texto-leyenda"> · NVO</span> : null}
        </>
      ),
    },
    { clave: 'estado', titulo: 'Estado', render: (f) => etiquetaEstadoElemento(f.estado) },
    {
      clave: 'marcas',
      titulo: 'Marcar',
      render: (f) => {
        if (f.nvo || (!f.pendiente && f.estado !== 'enviada')) return null;
        const botones = [];
        if (f.estado === 'programada' || f.estado === 'registrada') {
          botones.push(
            <Boton
              key="ne"
              tipo="Secundario"
              texto="No elaborada"
              tamano="Pequeno"
              deshabilitado={deshabilitado}
              alHacerClic={() =>
                alMarcar(
                  { marca: 'no_elaborada', clase: f.clase, id: f.id },
                  `no elaborada: ${f.elemento}`
                )
              }
            />
          );
        }
        if (f.estado === 'enviada') {
          botones.push(
            <Boton
              key="nd"
              tipo="Secundario"
              texto="No entregada"
              tamano="Pequeno"
              deshabilitado={deshabilitado}
              alHacerClic={() =>
                alMarcar(
                  { marca: 'no_entregada', clase: f.clase, id: f.id },
                  `no entregada: ${f.elemento}`
                )
              }
            />
          );
        }
        return botones;
      },
    },
  ];

  const pendientesSeccion = filas.filter((f) => f.pendiente && !f.nvo).length;
  return (
    <>
      <div className="acciones-seccion">
        <Boton
          texto={`Confirmar sección (${pendientesSeccion})`}
          deshabilitado={deshabilitado || pendientesSeccion === 0}
          alHacerClic={alConfirmarSeccion}
        />
      </div>
      <Tabla
        columnas={columnas}
        filas={filas}
        mapearAMovil={(f) => ({
          titulo: f.elemento,
          detalle: `${f.paciente} · ${f.cama}`,
          valor: etiquetaEstadoElemento(f.estado),
        })}
      />
    </>
  );
}
