import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate, useSearchParams } from 'react-router';
import { api } from '../../api/cliente.js';
import { Pantalla } from '../../components/layout/index.js';
import {
  AccionEnLinea,
  CampoTexto,
  Chip,
  GrupoChipsFiltro,
  Seccion,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import estilos from './Acceso.module.css';

export function UsuariosPage({
  sesion,
  rolBase,
  menu,
  rutaActual = '/admin/usuarios',
  alSalir,
  tema,
  alCambiarTema,
}) {
  const navegar = useNavigate();
  const [params] = useSearchParams();
  const [q, setQ] = useState('');
  const [estadoFiltro, setEstadoFiltro] = useState('');
  const [sinActividad, setSinActividad] = useState(params.get('sin_actividad') === '30');
  const [pagina, setPagina] = useState(1);

  const queryStr = new URLSearchParams();
  queryStr.set('pagina', String(pagina));
  queryStr.set('tamano', '50');
  if (q.trim()) queryStr.set('q', q.trim());
  if (estadoFiltro) queryStr.set('estado', estadoFiltro);
  if (sinActividad) queryStr.set('sin_actividad', '30');

  const consulta = useQuery({
    queryKey: ['acceso', 'usuarios', queryStr.toString()],
    queryFn: () => api(`/usuarios?${queryStr.toString()}`),
  });

  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos || d.elementos.length === 0,
    tituloVacio: 'Sin usuarios para mostrar',
    detalleVacio: 'Ajusta los filtros o crea un usuario nuevo.',
  });

  const columnas = [
    { clave: 'nombre_completo', titulo: 'Nombre' },
    { clave: 'usuario', titulo: 'Usuario' },
    {
      clave: 'rol',
      titulo: 'Rol',
      render: (fila) => fila.rol?.nombre ?? '—',
    },
    {
      clave: 'estado',
      titulo: 'Estado',
      render: (fila) => (
        <Chip
          texto={fila.estado === 'activo' ? 'Activo' : 'Desactivado'}
          tipo={fila.estado === 'activo' ? 'EnLinea' : 'Cambio'}
        />
      ),
    },
    {
      clave: 'acciones',
      titulo: 'Acciones',
      render: (fila) => (
        <Link to={`/admin/usuarios/${fila.id}`} className={estilos.enlaceSecundario}>
          Ver detalle
        </Link>
      ),
    },
  ];

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual}
      horario="NoAplica"
      titulo="Usuarios"
      accionPrimaria={{
        texto: 'Nuevo usuario',
        alHacerClic: () => navegar('/admin/usuarios/nuevo'),
      }}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <Seccion titulo="Filtros">
        <div className={estilos.rejillaFormulario}>
          <CampoTexto
            etiqueta="Buscar por nombre o usuario"
            nombre="q"
            valor={q}
            alCambiar={(v) => {
              setQ(v);
              setPagina(1);
            }}
            placeholder="Ej. npardo"
          />
          <div className={estilos.filaAcciones}>
            <GrupoChipsFiltro etiqueta="Estado de cuenta">
              <Chip
                texto="Todos"
                esRadio
                seleccionado={estadoFiltro === ''}
                tipo={estadoFiltro === '' ? 'FiltroActivo' : 'Filtro'}
                alHacerClic={() => {
                  setEstadoFiltro('');
                  setPagina(1);
                }}
              />
              <Chip
                texto="Activos"
                esRadio
                seleccionado={estadoFiltro === 'activo'}
                tipo={estadoFiltro === 'activo' ? 'FiltroActivo' : 'Filtro'}
                alHacerClic={() => {
                  setEstadoFiltro('activo');
                  setPagina(1);
                }}
              />
              <Chip
                texto="Desactivados"
                esRadio
                seleccionado={estadoFiltro === 'desactivado'}
                tipo={estadoFiltro === 'desactivado' ? 'FiltroActivo' : 'Filtro'}
                alHacerClic={() => {
                  setEstadoFiltro('desactivado');
                  setPagina(1);
                }}
              />
            </GrupoChipsFiltro>
            <Chip
              texto="Sin actividad > 30 días"
              tipo={sinActividad ? 'FiltroActivo' : 'Filtro'}
              alHacerClic={() => {
                setSinActividad((v) => !v);
                setPagina(1);
              }}
            />
          </div>
        </div>
      </Seccion>

      {!estado.listo ? (
        estado.elemento
      ) : (
        <Tabla
          columnas={columnas}
          filas={consulta.data.elementos}
          paginacion={{
            pagina,
            total: consulta.data.total,
            tamano: consulta.data.tamano,
          }}
          alCambiarPagina={setPagina}
          mapearAMovil={(fila) => ({
            titulo: fila.nombre_completo,
            subtitulo: `${fila.usuario} · ${fila.rol?.nombre ?? ''}`,
            etiqueta: fila.estado === 'activo' ? 'Activo' : 'Desactivado',
            accion: (
              <AccionEnLinea
                texto="Ver detalle"
                alHacerClic={() => navegar(`/admin/usuarios/${fila.id}`)}
              />
            ),
          })}
        />
      )}
    </Pantalla>
  );
}
