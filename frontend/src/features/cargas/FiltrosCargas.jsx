import { CampoTexto, Chip, GrupoChipsFiltro, Selector } from '../../components/ui/index.js';
import { ESTADOS_CARGA, TIPOS_CARGA } from './tipos.js';
import estilos from './PanelRevisarCarga.module.css';

/** Filtros de las listas de cargas: tipo (chips), búsqueda `q`, estado, tardías y rango de fechas. */
export function FiltrosCargas({ tipos, valores, alCambiar }) {
  const cambiar = (campo) => (valor) => alCambiar({ ...valores, [campo]: valor, pagina: 1 });
  const rangoInvalido = Boolean(valores.desde && valores.hasta && valores.desde > valores.hasta);
  return (
    <div className={estilos.filtros}>
      {tipos.length > 1 ? (
        <GrupoChipsFiltro etiqueta="Tipo de carga">
          <Chip
            esRadio
            texto="Todas"
            seleccionado={!valores.tipo}
            alHacerClic={() => cambiar('tipo')('')}
          />
          {tipos.map((t) => (
            <Chip
              key={t}
              esRadio
              texto={TIPOS_CARGA[t]?.etiqueta ?? t}
              seleccionado={valores.tipo === t}
              alHacerClic={() => cambiar('tipo')(t)}
            />
          ))}
        </GrupoChipsFiltro>
      ) : null}
      <CampoTexto
        etiqueta="Buscar"
        placeholder="Archivo o persona"
        valor={valores.q ?? ''}
        alCambiar={cambiar('q')}
      />
      <Selector
        etiqueta="Estado"
        valor={valores.estado ?? ''}
        opciones={Object.entries(ESTADOS_CARGA).map(([valor, etiqueta]) => ({ valor, etiqueta }))}
        placeholder="Elige una opción"
        alCambiar={cambiar('estado')}
      />
      <Selector
        etiqueta="Cargas tardías"
        valor={valores.tardia ?? ''}
        opciones={[
          { valor: 'true', etiqueta: 'Solo tardías' },
          { valor: 'false', etiqueta: 'Solo a tiempo' },
        ]}
        placeholder="Todas"
        alCambiar={cambiar('tardia')}
      />
      <CampoTexto etiqueta="Desde" fecha valor={valores.desde ?? ''} alCambiar={cambiar('desde')} />
      <CampoTexto
        etiqueta="Hasta"
        fecha
        valor={valores.hasta ?? ''}
        mensajeError={
          rangoInvalido ? 'La fecha inicial no puede ser mayor que la final.' : undefined
        }
        alCambiar={cambiar('hasta')}
      />
    </div>
  );
}
