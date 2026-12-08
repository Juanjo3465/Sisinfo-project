import { useState } from 'react';
import {
  Aviso,
  Chip,
  GrupoChipsFiltro,
  Selector,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { formatearFechaHora } from '../../formato.js';
import { hoyLocal, useProgramacionDelDia, useServicios } from './api.js';
import { FiltroFechaFranja } from './FiltroFechaFranja.jsx';
import { PantallaProgramacion } from './PantallaProgramacion.jsx';
import { TablaDietas } from './TablaDietas.jsx';
import { opcionesPisos, opcionesSecciones, rutaDetalleDe } from './textos.js';
import estilos from './Programacion.module.css';

export function ListaDelDia({ consulta, rolBase }) {
  const estado = useEstadoDeConsulta(consulta, {
    tituloVacio: 'Sin programación',
    detalleVacio: 'Todavía no hay una versión publicada para esta franja.',
  });
  if (!estado.listo) return estado.elemento;
  const datos = consulta.data;
  if (!datos.version) {
    return (
      <Aviso
        titulo="Sin programación publicada"
        detalle="Nutrición todavía no ha publicado la lista de esta franja."
      />
    );
  }
  const verSalud = datos.servicios.some((s) =>
    s.secciones.some((sec) => sec.dietas.some((d) => 'observaciones' in d))
  );
  return (
    <>
      <p className="texto-secundario">
        Versión {datos.version.numero} · {datos.definitiva ? 'Definitiva' : 'Vigente'} · publicada{' '}
        {formatearFechaHora(datos.version.publicada_en)}
      </p>
      {datos.servicios.length === 0 ? (
        <Aviso titulo="Sin dietas" detalle="No hay dietas con estos filtros." />
      ) : null}
      {datos.servicios.map((servicio) =>
        servicio.secciones.map((seccion) => (
          <section key={seccion.id} className={estilos.seccion} aria-label={seccion.nombre}>
            <h2 className="texto-subtitulo">
              Piso {servicio.piso} · {seccion.codigo} {seccion.nombre}
            </h2>
            <TablaDietas
              dietas={seccion.dietas}
              verSalud={verSalud}
              rutaDetalle={rutaDetalleDe(rolBase)}
            />
          </section>
        ))
      )}
    </>
  );
}

export function DietasDelDiaPage({ propsPantalla }) {
  const [filtro, setFiltro] = useState({ fecha: hoyLocal(), franjaId: '' });
  const [servicioId, setServicioId] = useState('');
  const [seccionId, setSeccionId] = useState('');
  const [prioritarias, setPrioritarias] = useState(false);
  const [conCambios, setConCambios] = useState(false);
  const [conExtras, setConExtras] = useState(false);
  const servicios = useServicios();
  const consulta = useProgramacionDelDia({
    fecha: filtro.fecha,
    franja_id: filtro.franjaId,
    servicio_id: servicioId || undefined,
    seccion_id: seccionId || undefined,
    prioritaria: prioritarias ? true : undefined,
    con_cambios: conCambios ? true : undefined,
    con_extras: conExtras ? true : undefined,
  });
  return (
    <PantallaProgramacion propsPantalla={propsPantalla} titulo={propsPantalla.titulo}>
      <FiltroFechaFranja fecha={filtro.fecha} franjaId={filtro.franjaId} alCambiar={setFiltro} />
      <div className={estilos.filtros}>
        <Selector
          etiqueta="Piso"
          valor={servicioId}
          placeholder="Todos"
          opciones={opcionesPisos(servicios.data)}
          alCambiar={(valor) => {
            setServicioId(valor);
            setSeccionId('');
          }}
          mostrarAyuda={false}
        />
        <Selector
          etiqueta="Sección"
          valor={seccionId}
          placeholder="Todas"
          opciones={opcionesSecciones(servicios.data, servicioId)}
          alCambiar={setSeccionId}
          mostrarAyuda={false}
        />
      </div>
      <GrupoChipsFiltro etiqueta="Mostrar">
        <Chip
          texto="Solo prioritarias"
          seleccionado={prioritarias}
          alHacerClic={() => setPrioritarias(!prioritarias)}
        />
        <Chip
          texto="Solo con cambios"
          seleccionado={conCambios}
          alHacerClic={() => setConCambios(!conCambios)}
        />
        <Chip
          texto="Solo con extras"
          seleccionado={conExtras}
          alHacerClic={() => setConExtras(!conExtras)}
        />
      </GrupoChipsFiltro>
      {filtro.franjaId ? (
        <ListaDelDia consulta={consulta} rolBase={propsPantalla.rolBase} />
      ) : (
        <Aviso titulo="Elige una franja" detalle="Escoge la fecha y la comida que quieres ver." />
      )}
    </PantallaProgramacion>
  );
}
