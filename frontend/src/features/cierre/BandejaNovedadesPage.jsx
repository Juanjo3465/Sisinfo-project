// Bandeja de novedades (P9, T6) [API 12]. Compartida por los 5 roles destino.
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import { Chip, GrupoChipsFiltro, Tabla, useEstadoDeConsulta } from '../../components/ui/index.js';
import { formatearPesos } from '../../formato.js';
import { ETIQUETA_ESTADO, ETIQUETA_TIPO, useNovedades } from './api.js';
import estilos from './Cierre.module.css';

const ESTADOS = [
  { valor: '', texto: 'Todas' },
  { valor: 'abierta', texto: 'Abiertas' },
  { valor: 'resuelta_se_paga', texto: 'Se paga' },
  { valor: 'resuelta_no_se_paga', texto: 'No se paga' },
  { valor: 'cerrada', texto: 'Cerradas' },
];

export function BandejaNovedadesPage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  const navegar = useNavigate();
  const { usuario } = useSesion();
  const base = usuario?.rol_base ?? rolBase ?? '';
  const [estado, setEstado] = useState('abierta');
  const consulta = useNovedades({ estado: estado || undefined });
  const estadoConsulta = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos || d.elementos.length === 0,
    tituloVacio: 'No tienes novedades',
  });
  const elementos = consulta.data?.elementos ?? [];

  const rutaDetalle = (id) =>
    base === 'hoteleria' ? `/hoteleria/novedades/${id}` : `/${base}/novedades/${id}`;

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={base === 'hoteleria' ? '/hoteleria/novedades' : `/${base}/novedades`}
      horario="NoAplica"
      titulo="Novedades"
      subtitulo="Lo que hay que revisar del periodo"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <GrupoChipsFiltro etiqueta="Estado de la novedad" className={estilos.filtros}>
        {ESTADOS.map((e) => (
          <Chip
            key={e.valor}
            texto={e.texto}
            esRadio
            seleccionado={estado === e.valor}
            alHacerClic={() => setEstado(e.valor)}
          />
        ))}
      </GrupoChipsFiltro>

      {!estadoConsulta.listo ? (
        estadoConsulta.elemento
      ) : (
        <Tabla
          columnas={[
            { clave: 'tipo', titulo: 'Novedad', render: (f) => ETIQUETA_TIPO[f.tipo] ?? f.tipo },
            { clave: 'fecha_servicio', titulo: 'Fecha' },
            {
              clave: 'estado',
              titulo: 'Estado',
              render: (f) =>
                f.cerrada_por_carga_id
                  ? 'Cerrada por una carga tardía'
                  : (ETIQUETA_ESTADO[f.estado] ?? f.estado),
            },
            {
              clave: 'valor_en_juego',
              titulo: 'Valor en juego',
              render: (f) => formatearPesos(f.valor_en_juego),
            },
            {
              clave: 'acciones',
              titulo: '',
              render: (f) => (
                <button
                  type="button"
                  className={estilos.enlace}
                  onClick={() => navegar(rutaDetalle(f.id))}
                >
                  Ver
                </button>
              ),
            },
          ]}
          filas={elementos}
          mapearAMovil={(f) => ({
            titulo: ETIQUETA_TIPO[f.tipo] ?? f.tipo,
            subtitulo: `${f.fecha_servicio} · ${ETIQUETA_ESTADO[f.estado] ?? f.estado}`,
            accion: (
              <button
                type="button"
                className={estilos.enlace}
                onClick={() => navegar(rutaDetalle(f.id))}
              >
                Ver
              </button>
            ),
          })}
        />
      )}
    </Pantalla>
  );
}
