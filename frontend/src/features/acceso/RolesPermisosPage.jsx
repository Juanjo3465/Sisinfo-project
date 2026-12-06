import { useQuery } from '@tanstack/react-query';
import { Link, useNavigate, useParams } from 'react-router';
import { api } from '../../api/cliente.js';
import { Pantalla } from '../../components/layout/index.js';
import {
  AccionEnLinea,
  Chip,
  ParesClaveValor,
  Seccion,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import estilos from './Acceso.module.css';

export function RolesPermisosPage({
  sesion,
  rolBase,
  menu,
  rutaActual = '/admin/roles',
  alSalir,
  tema,
  alCambiarTema,
}) {
  const { id } = useParams();
  const navegar = useNavigate();

  const listaQuery = useQuery({
    queryKey: ['acceso', 'roles'],
    queryFn: () => api('/roles'),
    enabled: !id,
  });

  const detalleQuery = useQuery({
    queryKey: ['acceso', 'rol', id],
    queryFn: () => api(`/roles/${id}`),
    enabled: Boolean(id),
  });

  const estadoLista = useEstadoDeConsulta(listaQuery, {
    estaVacio: (d) => !Array.isArray(d) || d.length === 0,
    tituloVacio: 'Sin roles registrados',
  });

  const estadoDetalle = useEstadoDeConsulta(detalleQuery, {
    estaVacio: (d) => !d,
  });

  if (id) {
    return (
      <Pantalla
        sesion={sesion}
        rolBase={rolBase}
        menu={menu}
        rutaActual={rutaActual}
        horario="NoAplica"
        migas={[{ texto: 'Roles y permisos', a: '/admin/roles' }]}
        destinoVolver="/admin/roles"
        titulo={detalleQuery.data?.nombre ?? 'Detalle del rol'}
        alSalir={alSalir}
        tema={tema}
        alCambiarTema={alCambiarTema}
      >
        {!estadoDetalle.listo ? (
          estadoDetalle.elemento
        ) : (
          <>
            <Seccion titulo="Resumen del rol">
              <ParesClaveValor
                pares={[
                  { clave: 'Código', valor: detalleQuery.data.codigo },
                  { clave: 'Descripción', valor: detalleQuery.data.descripcion },
                  { clave: 'Alcance', valor: detalleQuery.data.alcance },
                ]}
              />
            </Seccion>

            <Seccion titulo="Permisos asignados">
              <Tabla
                columnas={[
                  { clave: 'codigo', titulo: 'Código' },
                  { clave: 'accion', titulo: 'Acción' },
                  {
                    clave: 'reservado_lider',
                    titulo: 'Reservado líder',
                    render: (f) => (
                      <Chip
                        texto={f.reservado_lider ? 'Solo líder' : 'General'}
                        tipo={f.reservado_lider ? 'Contingencia' : 'EnLinea'}
                      />
                    ),
                  },
                  {
                    clave: 'alcance',
                    titulo: 'Alcance',
                    render: (f) => f.alcance ?? '—',
                  },
                ]}
                filas={detalleQuery.data.permisos.map((p) => ({ ...p, id: p.codigo }))}
              />
            </Seccion>

            <Seccion titulo="Usuarios activos con este rol">
              <Tabla
                columnas={[
                  { clave: 'nombre_completo', titulo: 'Nombre' },
                  { clave: 'usuario', titulo: 'Usuario' },
                  {
                    clave: 'dependencia',
                    titulo: 'Dependencia',
                    render: (f) => f.dependencia ?? '—',
                  },
                ]}
                filas={detalleQuery.data.usuarios_activos}
              />
            </Seccion>
          </>
        )}
      </Pantalla>
    );
  }

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual}
      horario="NoAplica"
      titulo="Roles y permisos"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      {!estadoLista.listo ? (
        estadoLista.elemento
      ) : (
        <Tabla
          columnas={[
            { clave: 'nombre', titulo: 'Rol' },
            { clave: 'alcance', titulo: 'Alcance' },
            { clave: 'usuarios_activos', titulo: 'Usuarios activos' },
            {
              clave: 'acciones',
              titulo: 'Detalle',
              render: (fila) => (
                <Link to={`/admin/roles/${fila.id}`} className={estilos.enlaceSecundario}>
                  Ver detalle del rol
                </Link>
              ),
            },
          ]}
          filas={listaQuery.data}
          mapearAMovil={(fila) => ({
            titulo: fila.nombre,
            subtitulo: `${fila.usuarios_activos} usuarios activos`,
            accion: (
              <AccionEnLinea
                texto="Ver detalle del rol"
                alHacerClic={() => navegar(`/admin/roles/${fila.id}`)}
              />
            ),
          })}
        />
      )}
    </Pantalla>
  );
}
