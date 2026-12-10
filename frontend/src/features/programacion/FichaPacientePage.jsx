import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import {
  Aviso,
  CampoTexto,
  ParesClaveValor,
  Seccion,
  Selector,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { formatearFechaCorta, formatearFechaHora } from '../../formato.js';
import { useConsumosPaciente, useFranjasPacientes, usePaciente } from './api.js';
import { PantallaProgramacion } from './PantallaProgramacion.jsx';
import { filaDieta, rutaDetalleDe } from './textos.js';
import estilos from './Programacion.module.css';

const TAMANO = 25;

function filasDietas(dietas, franjas) {
  return dietas.map((d) => ({
    ...filaDieta(d, { conFecha: true }),
    franja: franjas[d.franja_id] ?? `Franja ${d.franja_id}`,
  }));
}

function DietasDeHoy({ ficha, franjas, rutaDetalle }) {
  if (!ficha.dietas_de_hoy.length) {
    return <p className="texto-secundario">No tiene dietas programadas hoy.</p>;
  }
  return (
    <Tabla
      columnas={[
        { clave: 'franja', titulo: 'Franja' },
        { clave: 'dieta', titulo: 'Dieta' },
        { clave: 'adicionales', titulo: 'Adicionales' },
        { clave: 'restricciones', titulo: 'Restricciones' },
        { clave: 'estado', titulo: 'Estado' },
      ]}
      filas={filasDietas(ficha.dietas_de_hoy, franjas)}
      mapearAMovil={(fila) => ({
        titulo: `${fila.franja} · ${fila.dieta}`,
        detalle: [fila.adicionales, fila.restricciones].filter(Boolean).join(' · '),
        valor: fila.estado,
        a: rutaDetalle ? rutaDetalle(fila.id) : undefined,
      })}
    />
  );
}

function HistorialConsumo({ pacienteId, franjas, franjasLista }) {
  const [filtros, setFiltros] = useState({ desde: '', hasta: '', franjaId: '', pagina: 1 });
  const rangoInvalido = Boolean(filtros.desde && filtros.hasta && filtros.desde > filtros.hasta);
  const consulta = useConsumosPaciente(
    pacienteId,
    {
      desde: filtros.desde,
      hasta: filtros.hasta,
      franja_id: filtros.franjaId || undefined,
      pagina: filtros.pagina,
      tamano: TAMANO,
    },
    { habilitado: !rangoInvalido }
  );
  const estado = useEstadoDeConsulta(consulta, {
    tituloVacio: 'Sin consumos',
    detalleVacio: 'No hay dietas en ese rango de fechas.',
  });
  return (
    <>
      <div className={estilos.filtros}>
        <CampoTexto
          etiqueta="Desde"
          tipo="date"
          valor={filtros.desde}
          alCambiar={(desde) => setFiltros({ ...filtros, desde, pagina: 1 })}
          mostrarAyuda={false}
        />
        <CampoTexto
          etiqueta="Hasta"
          tipo="date"
          valor={filtros.hasta}
          alCambiar={(hasta) => setFiltros({ ...filtros, hasta, pagina: 1 })}
          mensajeError={rangoInvalido ? 'La fecha final es anterior a la inicial.' : undefined}
        />
        <Selector
          etiqueta="Franja"
          valor={filtros.franjaId}
          placeholder="Todas"
          opciones={franjasLista.map((f) => ({ valor: String(f.id), etiqueta: f.nombre }))}
          alCambiar={(franjaId) => setFiltros({ ...filtros, franjaId, pagina: 1 })}
          mostrarAyuda={false}
        />
      </div>
      {estado.listo ? (
        <>
          <Tabla
            columnas={[
              { clave: 'fecha', titulo: 'Fecha' },
              { clave: 'franja', titulo: 'Franja' },
              { clave: 'dieta', titulo: 'Dieta' },
              { clave: 'adicionales', titulo: 'Adicionales' },
              { clave: 'estado', titulo: 'Estado' },
            ]}
            filas={filasDietas(consulta.data.elementos, franjas)}
            paginacion={{
              pagina: filtros.pagina,
              totalPaginas: Math.max(1, Math.ceil((consulta.data.total ?? 0) / TAMANO)),
              tamano: TAMANO,
            }}
            alCambiarPagina={(pagina) => setFiltros({ ...filtros, pagina })}
            mapearAMovil={(fila) => ({
              titulo: `${fila.fecha} · ${fila.franja}`,
              detalle: [fila.dieta, fila.adicionales].filter(Boolean).join(' · '),
              valor: fila.estado,
            })}
          />
          {consulta.data.peticiones?.length ? (
            <Seccion titulo={`Peticiones extra en este rango: ${consulta.data.peticiones.length}`}>
              <Tabla
                columnas={[
                  { clave: 'fecha', titulo: 'Fecha' },
                  { clave: 'producto', titulo: 'Producto' },
                  { clave: 'franja', titulo: 'Franja' },
                  { clave: 'estado', titulo: 'Estado' },
                ]}
                filas={consulta.data.peticiones.map((p, indice) => ({
                  id: p.id ?? indice,
                  fecha: p.fecha ? formatearFechaCorta(p.fecha) : '—',
                  producto:
                    (p.producto ?? '—') + (p.cantidad && p.cantidad > 1 ? ` ×${p.cantidad}` : ''),
                  franja: p.franja ?? '—',
                  estado: p.estado ?? '—',
                }))}
                mapearAMovil={(p) => ({
                  titulo: `${p.fecha} · ${p.producto}`,
                  detalle: p.franja,
                  valor: p.estado,
                })}
              />
            </Seccion>
          ) : null}
        </>
      ) : (
        estado.elemento
      )}
    </>
  );
}

export function FichaPaciente({ pacienteId, rolBase }) {
  const consulta = usePaciente(pacienteId);
  const franjasConsulta = useFranjasPacientes();
  const franjasLista = franjasConsulta.data ?? [];
  const franjas = Object.fromEntries(franjasLista.map((f) => [f.id, f.nombre]));
  const estado = useEstadoDeConsulta(consulta, {
    tituloNoEncontrado: 'Paciente no encontrado',
    detalleNoEncontrado: 'El paciente no existe o ya no está disponible.',
  });
  if (!estado.listo) return estado.elemento;
  const ficha = consulta.data;
  return (
    <>
      {ficha.activo_en_censo === false ? (
        <Aviso tipo="Info" titulo="Paciente dado de alta: no figura en el último censo" />
      ) : null}
      <Seccion titulo={ficha.nombre}>
        <ParesClaveValor
          pares={[
            { clave: 'Historia clínica', valor: ficha.historia_clinica },
            { clave: 'Edad', valor: ficha.edad ?? '—' },
            {
              clave: 'Prioridad',
              valor: ficha.prioridad ? ficha.prioridad.criterio : 'Sin prioridad',
            },
            { clave: 'Piso', valor: ficha.servicio?.piso ?? '—' },
            {
              clave: 'Sección',
              valor: ficha.seccion?.codigo
                ? `${ficha.seccion.codigo} · ${ficha.seccion.nombre}`
                : '—',
            },
            { clave: 'Cama', valor: ficha.cama ?? '—' },
            {
              clave: 'Según el censo de',
              valor: ficha.censo_generado_en ? formatearFechaHora(ficha.censo_generado_en) : '—',
            },
          ]}
        />
      </Seccion>
      <Seccion titulo="Dieta y restricciones de hoy" descripcion={formatearFechaCorta(ficha.fecha)}>
        <DietasDeHoy ficha={ficha} franjas={franjas} rutaDetalle={rutaDetalleDe(rolBase)} />
      </Seccion>
      <Seccion titulo="Historial de consumo">
        <HistorialConsumo pacienteId={pacienteId} franjas={franjas} franjasLista={franjasLista} />
      </Seccion>
    </>
  );
}

export function FichaPacientePage({ propsPantalla }) {
  const { id } = useParams();
  const navegar = useNavigate();
  return (
    <PantallaProgramacion
      propsPantalla={propsPantalla}
      titulo="Ficha del paciente"
      alVolver={() => navegar(-1)}
    >
      <FichaPaciente pacienteId={id} rolBase={propsPantalla.rolBase} />
    </PantallaProgramacion>
  );
}
