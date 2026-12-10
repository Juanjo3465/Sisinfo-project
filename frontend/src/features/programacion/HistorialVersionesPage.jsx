import { useState } from 'react';
import {
  AccionEnLinea,
  CampoTexto,
  Selector,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { formatearFechaCorta, formatearFechaHora } from '../../formato.js';
import { useFranjasPacientes, useVersiones } from './api.js';
import { PantallaProgramacion } from './PantallaProgramacion.jsx';
import { ESTADOS_VERSION } from './textos.js';
import estilos from './Programacion.module.css';

const TAMANO = 25;

function Resultados({ consulta, franjas, pagina, alCambiarPagina }) {
  const estado = useEstadoDeConsulta(consulta, {
    tituloVacio: 'Sin versiones',
    detalleVacio: 'No hay versiones publicadas con estos filtros.',
  });
  if (!estado.listo) return estado.elemento;
  const datos = consulta.data;
  const filas = datos.elementos.map((v) => ({
    id: v.id,
    fecha: formatearFechaCorta(v.fecha),
    franja: franjas[v.franja_id] ?? `Franja ${v.franja_id}`,
    numero: `Versión ${v.numero}`,
    estado: ESTADOS_VERSION[v.estado] ?? v.estado,
    tardia: v.tardia ? 'Tardía' : '',
    publicada_en: formatearFechaHora(v.publicada_en),
  }));
  return (
    <Tabla
      columnas={[
        { clave: 'fecha', titulo: 'Fecha' },
        { clave: 'franja', titulo: 'Franja' },
        { clave: 'numero', titulo: 'Versión' },
        { clave: 'estado', titulo: 'Estado' },
        { clave: 'tardia', titulo: 'Tardía' },
        { clave: 'publicada_en', titulo: 'Publicada' },
        {
          clave: 'ver',
          titulo: 'Detalle',
          render: (fila) => (
            <AccionEnLinea
              texto="Ver versión"
              a={`/nutricion/programacion/versiones/${fila.id}`}
              nombreAccesible={`Ver ${fila.numero.toLowerCase()} del ${fila.fecha}`}
            />
          ),
        },
      ]}
      filas={filas}
      paginacion={{
        pagina,
        totalPaginas: Math.max(1, Math.ceil((datos.total ?? 0) / TAMANO)),
        tamano: TAMANO,
      }}
      alCambiarPagina={alCambiarPagina}
      mapearAMovil={(fila) => ({
        titulo: `${fila.fecha} · ${fila.franja}`,
        detalle: `${fila.numero} · ${fila.estado}`,
        valor: fila.publicada_en,
        a: `/nutricion/programacion/versiones/${fila.id}`,
      })}
    />
  );
}

export function HistorialVersionesPage({ propsPantalla }) {
  const [filtros, setFiltros] = useState({ desde: '', hasta: '', estado: '', pagina: 1 });
  const cambiar = (cambios) => setFiltros({ ...filtros, ...cambios, pagina: 1 });
  const franjas = useFranjasPacientes(filtros.desde || filtros.hasta || undefined);
  const nombres = Object.fromEntries((franjas.data ?? []).map((f) => [f.id, f.nombre]));
  const consulta = useVersiones({
    desde: filtros.desde,
    hasta: filtros.hasta,
    estado: filtros.estado,
    pagina: filtros.pagina,
    tamano: TAMANO,
  });
  return (
    <PantallaProgramacion
      propsPantalla={propsPantalla}
      titulo={propsPantalla.titulo}
      migas={[
        { texto: 'Inicio', a: propsPantalla.menu?.inicio ?? '/' },
        { texto: 'Historiales' },
        { texto: propsPantalla.titulo },
      ]}
    >
      <div className={estilos.filtros}>
        <CampoTexto
          etiqueta="Desde"
          tipo="date"
          valor={filtros.desde}
          alCambiar={(desde) => cambiar({ desde })}
          mostrarAyuda={false}
        />
        <CampoTexto
          etiqueta="Hasta"
          tipo="date"
          valor={filtros.hasta}
          alCambiar={(hasta) => cambiar({ hasta })}
          mostrarAyuda={false}
        />
        <Selector
          etiqueta="Estado"
          valor={filtros.estado}
          placeholder="Todos"
          opciones={Object.entries(ESTADOS_VERSION).map(([valor, etiqueta]) => ({
            valor,
            etiqueta,
          }))}
          alCambiar={(estado) => cambiar({ estado })}
          mostrarAyuda={false}
        />
      </div>
      <Resultados
        consulta={consulta}
        franjas={nombres}
        pagina={filtros.pagina}
        alCambiarPagina={(pagina) => setFiltros({ ...filtros, pagina })}
      />
    </PantallaProgramacion>
  );
}
