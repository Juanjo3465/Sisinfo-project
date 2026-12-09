import { useState } from 'react';
import { Link } from 'react-router';
import {
  CampoTexto,
  Seccion,
  Tabla,
  Vacio,
  useEstadoDeConsulta,
} from '../../../components/ui/index.js';
import { formatearFechaCorta } from '../../../formato.js';
import { useRegistrosPeriodo } from './api.js';
import { nombreFuente, rutaRegistros } from './textos.js';
import estilos from './DatosPeriodo.module.css';

const TAMANO = 25;

function texto(valor) {
  if (valor === null || valor === undefined || valor === '') return '—';
  if (typeof valor === 'object') return valor.nombre ?? valor.codigo ?? `#${valor.id}`;
  return String(valor);
}

export function TablaRegistrosPeriodo({ periodo, fuente }) {
  const [q, setQ] = useState('');
  const [pagina, setPagina] = useState(1);
  const consulta = useRegistrosPeriodo(periodo.id, {
    fuente,
    q: q.trim() || undefined,
    pagina,
    tamano: TAMANO,
  });
  const titulo = nombreFuente(fuente);
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => d?.disponible !== false && !d?.elementos?.length,
    tituloVacio: `Sin ${titulo.toLowerCase()} en el periodo`,
    detalleVacio: 'No hay registros con estos filtros.',
  });

  const columnas = [
    {
      clave: 'fecha',
      titulo: 'Fecha',
      render: (fila) => formatearFechaCorta(fila.fecha),
    },
    {
      clave: 'franja',
      titulo: 'Franja',
      render: (fila) => texto(fila.franja ?? fila.franja_nombre),
    },
    { clave: 'seccion', titulo: 'Sección', render: (fila) => texto(fila.seccion) },
    { clave: 'estado', titulo: 'Estado', render: (fila) => texto(fila.estado) },
    {
      clave: 'trazabilidad',
      titulo: 'Trazabilidad',
      render: (fila) => (
        <Link className={estilos.enlace} to={`${rutaRegistros(periodo.id)}/${fuente}/${fila.id}`}>
          Ver registro #{fila.id}
        </Link>
      ),
    },
  ];

  const datos = consulta.data;
  return (
    <Seccion titulo={titulo}>
      <div className={estilos.filtros}>
        <CampoTexto
          etiqueta="Buscar"
          valor={q}
          alCambiar={(valor) => {
            setQ(valor);
            setPagina(1);
          }}
          mostrarAyuda={false}
        />
      </div>
      {!estado.listo ? (
        estado.elemento
      ) : datos.disponible === false ? (
        <Vacio
          titulo={`${titulo}: aún no disponible`}
          detalle="Este módulo todavía no está activo. Los registros aparecerán aquí cuando lo esté."
        />
      ) : (
        <Tabla
          columnas={columnas}
          filas={datos.elementos}
          paginacion={{
            pagina,
            totalPaginas: Math.max(1, Math.ceil((datos.total ?? 0) / TAMANO)),
            tamano: TAMANO,
          }}
          alCambiarPagina={setPagina}
          mapearAMovil={(fila) => ({
            titulo: `${formatearFechaCorta(fila.fecha)} · ${texto(fila.franja ?? fila.franja_nombre)}`,
            detalle: texto(fila.seccion),
            valor: texto(fila.estado),
            a: `${rutaRegistros(periodo.id)}/${fuente}/${fila.id}`,
          })}
        />
      )}
    </Seccion>
  );
}
