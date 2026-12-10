// Periodos de liquidación (P10, T5) [PROTO p10/periodos-liquidacion.md], [API 6/13].
// La lista y el diálogo «Nuevo periodo» son de P2; P10 enlaza a la liquidación del periodo.
import { useState } from 'react';
import { Link } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import { Chip, GrupoChipsFiltro, Tabla, useEstadoDeConsulta } from '../../components/ui/index.js';
import { formatearFechaLarga } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import { NuevoPeriodoDialogo, usePeriodos } from '../parametros/index.js';
import { ESTADOS_PERIODO, etiquetaEstadoPeriodo } from './api.js';
import estilos from './Liquidacion.module.css';

const TITULO = 'Periodos de liquidación';
const TAMANO = 25;

const FILTROS_ESTADO = [{ valor: '', etiqueta: 'Todos' }, ...ESTADOS_PERIODO];

export function PeriodosLiquidacionPage({ propsPantalla }) {
  const { puede } = useSesion();
  const puedeEditar = puede('parametros.editar');
  const [estadoElegido, setEstadoElegido] = useState('');
  const [pagina, setPagina] = useState(1);
  const [dialogoAbierto, setDialogoAbierto] = useState(false);

  const consulta = usePeriodos({
    estado: estadoElegido || undefined,
    pagina,
    tamano: TAMANO,
  });
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (datos) => !datos?.elementos?.length,
    tituloVacio: 'Sin periodos de liquidación',
    detalleVacio: 'Abre el primer periodo del contrato para empezar a liquidar.',
  });

  const cambiarEstado = (valor) => {
    setEstadoElegido(valor);
    setPagina(1);
  };

  const columnas = [
    { clave: 'nombre', titulo: 'Periodo' },
    { clave: 'desde', titulo: 'Desde', render: (p) => formatearFechaLarga(p.desde) },
    { clave: 'hasta', titulo: 'Hasta', render: (p) => formatearFechaLarga(p.hasta) },
    {
      clave: 'estado',
      titulo: 'Estado',
      render: (p) => (
        <Chip
          texto={etiquetaEstadoPeriodo(p.estado)}
          tipo={p.estado === 'aprobado' ? 'FiltroActivo' : 'Filtro'}
        />
      ),
    },
    {
      clave: 'acciones',
      titulo: 'Acciones',
      render: (p) => (
        <span className={estilos.accionesEnLinea}>
          <Link to={`/hoteleria/periodos/${p.id}`} className={estilos.enlace}>
            Detalle
          </Link>
          <Link to={`/hoteleria/periodos/${p.id}/liquidacion`} className={estilos.enlace}>
            Liquidación
          </Link>
          <Link to={`/hoteleria/periodos/${p.id}/datos`} className={estilos.enlace}>
            Datos
          </Link>
        </span>
      ),
    },
  ];

  const totalPaginas = consulta.data
    ? Math.max(1, Math.ceil((consulta.data.total ?? 0) / (consulta.data.tamano || TAMANO)))
    : 1;

  return (
    <Pantalla
      {...propsPantalla}
      slotCampana={<Campana rolBase={propsPantalla.rolBase} />}
      horario="NoAplica"
      migas={[{ texto: 'Inicio', a: propsPantalla.menu?.inicio ?? '/' }, { texto: TITULO }]}
      titulo={TITULO}
      subtitulo="Consulta la liquidación de cada periodo del contrato."
      accionPrimaria={
        puedeEditar
          ? {
              texto: 'Nuevo periodo de liquidación',
              alHacerClic: () => setDialogoAbierto(true),
            }
          : undefined
      }
    >
      <div className={estilos.accionesEnLinea}>
        <GrupoChipsFiltro etiqueta="Estado del periodo" className={estilos.chips}>
          {FILTROS_ESTADO.map((f) => (
            <Chip
              key={f.valor || 'todos'}
              texto={f.etiqueta}
              esRadio
              seleccionado={estadoElegido === f.valor}
              alHacerClic={() => cambiarEstado(f.valor)}
            />
          ))}
        </GrupoChipsFiltro>
        <Link to="/hoteleria/liquidacion" className={estilos.enlace}>
          Liquidación por rango
        </Link>
      </div>

      {!estado.listo ? (
        estado.elemento
      ) : (
        <Tabla
          columnas={columnas}
          filas={consulta.data.elementos}
          mapearAMovil={(p) => ({
            titulo: p.nombre,
            detalle: `${formatearFechaLarga(p.desde)} a ${formatearFechaLarga(p.hasta)}`,
            valor: etiquetaEstadoPeriodo(p.estado),
            a: `/hoteleria/periodos/${p.id}/liquidacion`,
          })}
          paginacion={{
            pagina: consulta.data.pagina,
            tamano: consulta.data.tamano,
            totalPaginas,
          }}
          alCambiarPagina={setPagina}
        />
      )}

      {puedeEditar ? (
        <NuevoPeriodoDialogo
          abierto={dialogoAbierto}
          alCerrar={() => setDialogoAbierto(false)}
          alCreado={() => {
            setEstadoElegido('');
            setPagina(1);
          }}
        />
      ) : null}
    </Pantalla>
  );
}
