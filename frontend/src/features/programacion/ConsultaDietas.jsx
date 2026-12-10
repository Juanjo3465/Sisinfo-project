import { useState } from 'react';
import {
  CampoTexto,
  Chip,
  GrupoChipsFiltro,
  Selector,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { useDietas, useFranjasPacientes, useServicios } from './api.js';
import { TablaDietas } from './TablaDietas.jsx';
import { ESTADOS_DIETA, opcionesPisos, opcionesSecciones, rutaDetalleDe } from './textos.js';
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

export function ConsultaDietas({ rolBase, filtrosFijos = {} }) {
  const [filtros, setFiltros] = useState({
    desde: '',
    hasta: '',
    franja_id: '',
    servicio_id: '',
    seccion_id: '',
    prioritaria: false,
    q: '',
    estado: '',
    pagina: 1,
  });
  const franjas = useFranjasPacientes();
  const servicios = useServicios();
  const cambiar = (cambios) => setFiltros({ ...filtros, ...cambios, pagina: 1 });
  const rangoInvalido = Boolean(filtros.desde && filtros.hasta && filtros.desde > filtros.hasta);
  const consulta = useDietas(
    {
      desde: filtros.desde,
      hasta: filtros.hasta,
      franja_id: filtros.franja_id || undefined,
      servicio_id: filtros.servicio_id || undefined,
      seccion_id: filtros.seccion_id || undefined,
      prioritaria: filtros.prioritaria ? true : undefined,
      ...filtrosFijos,
      q: filtros.q || undefined,
      estado: filtros.estado,
      pagina: filtros.pagina,
      tamano: TAMANO,
    },
    { habilitado: !rangoInvalido }
  );
  return (
    <>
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
        {'franja_id' in filtrosFijos ? null : (
          <Selector
            etiqueta="Franja"
            valor={filtros.franja_id}
            placeholder="Todas"
            opciones={(franjas.data ?? []).map((f) => ({
              valor: String(f.id),
              etiqueta: f.nombre,
            }))}
            alCambiar={(franja_id) => cambiar({ franja_id })}
            mostrarAyuda={false}
          />
        )}
        {'servicio_id' in filtrosFijos ? null : (
          <Selector
            etiqueta="Piso"
            valor={filtros.servicio_id}
            placeholder="Todos"
            opciones={opcionesPisos(servicios.data)}
            alCambiar={(servicio_id) => cambiar({ servicio_id, seccion_id: '' })}
            mostrarAyuda={false}
          />
        )}
        {'seccion_id' in filtrosFijos ? null : (
          <Selector
            etiqueta="Sección"
            valor={filtros.seccion_id}
            placeholder="Todas"
            opciones={opcionesSecciones(
              servicios.data,
              filtrosFijos.servicio_id ?? filtros.servicio_id
            )}
            alCambiar={(seccion_id) => cambiar({ seccion_id })}
            mostrarAyuda={false}
          />
        )}
        <Selector
          etiqueta="Estado"
          valor={filtros.estado}
          placeholder="Todos"
          opciones={Object.entries(ESTADOS_DIETA).map(([valor, etiqueta]) => ({ valor, etiqueta }))}
          alCambiar={(estado) => cambiar({ estado })}
          mostrarAyuda={false}
        />
      </div>
      {'prioritaria' in filtrosFijos ? null : (
        <GrupoChipsFiltro etiqueta="Mostrar">
          <Chip
            texto="Solo prioritarias"
            seleccionado={filtros.prioritaria}
            alHacerClic={() => cambiar({ prioritaria: !filtros.prioritaria })}
          />
        </GrupoChipsFiltro>
      )}
      <Resultados
        consulta={consulta}
        pagina={filtros.pagina}
        alCambiarPagina={(pagina) => setFiltros({ ...filtros, pagina })}
        rolBase={rolBase}
      />
    </>
  );
}
