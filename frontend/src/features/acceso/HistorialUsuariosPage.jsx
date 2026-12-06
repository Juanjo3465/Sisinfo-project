import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';
import { Pantalla } from '../../components/layout/index.js';
import {
  CampoTexto,
  Chip,
  Seccion,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { formatearFechaHora } from './fechaHora.js';
import estilos from './Acceso.module.css';

const ETIQUETAS_ACCION = {
  creacion: 'Creación de usuario',
  edicion: 'Edición',
  cambio_de_rol: 'Cambio de rol',
  cambio_de_permisos: 'Cambio de permisos',
  desactivacion: 'Desactivación',
  reactivacion: 'Reactivación',
  restablecimiento: 'Restablecimiento de contraseña',
};

export function HistorialUsuariosPage({
  sesion,
  rolBase,
  menu,
  rutaActual = '/admin/historiales/usuarios',
  alSalir,
  tema,
  alCambiarTema,
}) {
  const [q, setQ] = useState('');
  const [accion, setAccion] = useState('');
  const [desde, setDesde] = useState('');
  const [hasta, setHasta] = useState('');
  const [pagina, setPagina] = useState(1);

  const params = new URLSearchParams();
  params.set('pagina', String(pagina));
  params.set('tamano', '50');
  if (q.trim()) params.set('q', q.trim());
  if (accion) params.set('accion', accion);
  if (desde) params.set('desde', desde);
  if (hasta) params.set('hasta', hasta);

  const consulta = useQuery({
    queryKey: ['acceso', 'cambios', params.toString()],
    queryFn: () => api(`/usuarios/cambios?${params.toString()}`),
  });

  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos || d.elementos.length === 0,
    tituloVacio: 'Sin cambios registrados',
    detalleVacio: 'No hay cambios de usuarios en el rango seleccionado.',
  });

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual}
      horario="NoAplica"
      titulo="Historial de usuarios y permisos"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <Seccion titulo="Filtros">
        <div className={estilos.rejillaFormulario}>
          <CampoTexto
            etiqueta="Buscar por usuario o motivo"
            nombre="q"
            valor={q}
            alCambiar={(v) => {
              setQ(v);
              setPagina(1);
            }}
          />
          <CampoTexto
            etiqueta="Desde"
            nombre="desde"
            fecha
            valor={desde}
            alCambiar={(v) => {
              setDesde(v);
              setPagina(1);
            }}
          />
          <CampoTexto
            etiqueta="Hasta"
            nombre="hasta"
            fecha
            valor={hasta}
            alCambiar={(v) => {
              setHasta(v);
              setPagina(1);
            }}
          />
          <div>
            <label htmlFor="filtro-accion-historial" className="texto-etiqueta">
              Acción
            </label>
            <select
              id="filtro-accion-historial"
              value={accion}
              onChange={(e) => {
                setAccion(e.target.value);
                setPagina(1);
              }}
            >
              <option value="">Todas</option>
              {Object.entries(ETIQUETAS_ACCION).map(([clave, etiqueta]) => (
                <option key={clave} value={clave}>
                  {etiqueta}
                </option>
              ))}
            </select>
          </div>
        </div>
      </Seccion>

      {!estado.listo ? (
        estado.elemento
      ) : (
        <Tabla
          columnas={[
            {
              clave: 'en',
              titulo: 'Fecha',
              render: (f) => formatearFechaHora(f.en),
            },
            {
              clave: 'accion',
              titulo: 'Acción',
              render: (f) => <Chip texto={ETIQUETAS_ACCION[f.accion] ?? f.accion} tipo="Cambio" />,
            },
            {
              clave: 'usuario',
              titulo: 'Usuario afectado',
              render: (f) => f.usuario?.nombre_completo ?? '—',
            },
            { clave: 'motivo', titulo: 'Motivo' },
            {
              clave: 'realizado_por',
              titulo: 'Realizado por',
              render: (f) => f.realizado_por?.nombre_completo ?? '—',
            },
          ]}
          filas={consulta.data.elementos}
          mapearAMovil={(f) => ({
            titulo: f.usuario?.nombre_completo ?? '—',
            subtitulo: `${ETIQUETAS_ACCION[f.accion] ?? f.accion} · ${formatearFechaHora(f.en)}`,
            detalle: f.motivo,
            estado: <Chip texto={ETIQUETAS_ACCION[f.accion] ?? f.accion} tipo="Cambio" />,
          })}
          paginacion={{
            pagina,
            total: consulta.data.total,
            tamano: consulta.data.tamano,
          }}
          alCambiarPagina={setPagina}
        />
      )}
    </Pantalla>
  );
}
