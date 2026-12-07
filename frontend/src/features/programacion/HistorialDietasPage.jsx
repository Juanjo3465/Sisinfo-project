import { useState } from 'react';
import { CampoTexto, Selector, useEstadoDeConsulta } from '../../components/ui/index.js';
import { useDietas } from './api.js';
import { PantallaProgramacion } from './PantallaProgramacion.jsx';
import { TablaDietas } from './TablaDietas.jsx';
import { ESTADOS_DIETA, rutaDetalleDe } from './textos.js';
import estilos from './Programacion.module.css';

const TAMANO = 25;

function Resultados({ consulta, pagina, alCambiarPagina, rolBase }) {
  const estado = useEstadoDeConsulta(consulta, {
    tituloVacio: 'Sin dietas',
    detalleVacio: 'No hay dietas con estos filtros.',
  });
  if (!estado.listo) return estado.elemento;
  const datos = consulta.data;
  const verSalud = datos.elementos.some((d) => 'observaciones' in d);
  return (
    <TablaDietas
      dietas={datos.elementos}
      conFecha
      verSalud={verSalud}
      paginacion={{
        pagina,
        totalPaginas: Math.max(1, Math.ceil((datos.total ?? 0) / TAMANO)),
        tamano: TAMANO,
      }}
      alCambiarPagina={alCambiarPagina}
      rutaDetalle={rutaDetalleDe(rolBase)}
    />
  );
}

export function HistorialDietasPage({ propsPantalla }) {
  const [filtros, setFiltros] = useState({ desde: '', hasta: '', q: '', estado: '', pagina: 1 });
  const cambiar = (cambios) => setFiltros({ ...filtros, ...cambios, pagina: 1 });
  const rangoInvalido = Boolean(filtros.desde && filtros.hasta && filtros.desde > filtros.hasta);
  const consulta = useDietas(
    {
      desde: filtros.desde,
      hasta: filtros.hasta,
      q: filtros.q || undefined,
      estado: filtros.estado,
      pagina: filtros.pagina,
      tamano: TAMANO,
    },
    { habilitado: !rangoInvalido }
  );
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
          etiqueta="Buscar"
          placeholder="Cama, paciente, historia o dieta"
          valor={filtros.q}
          alCambiar={(q) => cambiar({ q })}
          mostrarAyuda={false}
        />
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
          mensajeError={rangoInvalido ? 'La fecha final es anterior a la inicial.' : undefined}
        />
        <Selector
          etiqueta="Estado"
          valor={filtros.estado}
          placeholder="Todos"
          opciones={Object.entries(ESTADOS_DIETA).map(([valor, etiqueta]) => ({ valor, etiqueta }))}
          alCambiar={(estado) => cambiar({ estado })}
          mostrarAyuda={false}
        />
      </div>
      <Resultados
        consulta={consulta}
        pagina={filtros.pagina}
        alCambiarPagina={(pagina) => setFiltros({ ...filtros, pagina })}
        rolBase={propsPantalla.rolBase}
      />
    </PantallaProgramacion>
  );
}
