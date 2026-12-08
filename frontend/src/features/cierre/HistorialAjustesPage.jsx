// Historial de ajustes del periodo (P9, T6) [API 12].
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import { Boton, CampoTexto, Tabla, useEstadoDeConsulta } from '../../components/ui/index.js';
import { formatearPesos } from '../../formato.js';
import { useAjustesPeriodo } from './api.js';
import estilos from './Cierre.module.css';

const ETIQUETA_ACCION = {
  anadir: 'Añadir',
  anular: 'Anular',
  modificar: 'Modificar',
  valor: 'Valor',
};

export function HistorialAjustesPage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  const navegar = useNavigate();
  const { puede } = useSesion();
  const [periodoId, setPeriodoId] = useState('');
  const consulta = useAjustesPeriodo(periodoId ? Number(periodoId) : null);
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos || d.elementos.length === 0,
    tituloVacio: 'Sin ajustes en este periodo',
  });
  const elementos = consulta.data?.elementos ?? [];

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual="/hoteleria/historiales/ajustes"
      horario="NoAplica"
      titulo="Historial de ajustes"
      subtitulo="Ajustes registrados por periodo"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <div className={estilos.formulario}>
        <CampoTexto
          etiqueta="Periodo (id)"
          nombre="periodo_id"
          valor={periodoId}
          alCambiar={setPeriodoId}
          placeholder="Ej. 22"
        />
      </div>

      {!periodoId ? (
        <p className="texto-secundario">Indica el periodo para ver sus ajustes.</p>
      ) : !estado.listo ? (
        estado.elemento
      ) : (
        <Tabla
          columnas={[
            {
              clave: 'accion',
              titulo: 'Acción',
              render: (f) => ETIQUETA_ACCION[f.accion] ?? f.accion,
            },
            { clave: 'concepto', titulo: 'Concepto', render: (f) => f.concepto ?? '—' },
            { clave: 'registros', titulo: 'Registros' },
            { clave: 'valor', titulo: 'Valor', render: (f) => formatearPesos(f.valor) },
            {
              clave: 'acciones',
              titulo: '',
              render: (f) => (
                <button
                  type="button"
                  className={estilos.enlace}
                  onClick={() => navegar(`/hoteleria/ajustes/${f.id}`)}
                >
                  Ver
                </button>
              ),
            },
          ]}
          filas={elementos}
          mapearAMovil={(f) => ({
            titulo: `${ETIQUETA_ACCION[f.accion] ?? f.accion} · ${formatearPesos(f.valor)}`,
            subtitulo: f.observacion,
          })}
        />
      )}

      {puede('ajustes.registrar') ? (
        <div className={estilos.filaAcciones}>
          <Boton
            tipo="Secundario"
            texto="Nuevo ajuste"
            alHacerClic={() => navegar('/hoteleria/ajustes/nuevo')}
          />
        </div>
      ) : null}
    </Pantalla>
  );
}
