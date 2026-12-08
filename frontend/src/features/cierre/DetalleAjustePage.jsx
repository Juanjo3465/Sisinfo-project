// Detalle de un ajuste (P9, T6) [API 12].
import { useParams } from 'react-router';
import { Pantalla } from '../../components/layout/index.js';
import { Seccion, useEstadoDeConsulta } from '../../components/ui/index.js';
import { formatearPesos } from '../../formato.js';
import { useAjuste } from './api.js';
import estilos from './Cierre.module.css';

const ETIQUETA_ACCION = {
  anadir: 'Añadir registros',
  anular: 'Anular registros',
  modificar: 'Modificar registros',
  valor: 'Ajuste de valor',
};

export function DetalleAjustePage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  const { id } = useParams();
  const consulta = useAjuste(Number(id));
  const estado = useEstadoDeConsulta(consulta, { estaVacio: () => false });
  const ajuste = consulta.data;

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual="/hoteleria/historiales/ajustes"
      horario="NoAplica"
      migas={[{ texto: 'Historial de ajustes', a: '/hoteleria/historiales/ajustes' }]}
      destinoVolver="/hoteleria/historiales/ajustes"
      titulo="Detalle del ajuste"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      {!estado.listo ? (
        estado.elemento
      ) : (
        <Seccion titulo={ETIQUETA_ACCION[ajuste.accion] ?? ajuste.accion}>
          <dl className={estilos.listaConteo}>
            <div>
              <dt className="texto-etiqueta">Valor</dt>
              <dd className="texto-cuerpo">{formatearPesos(ajuste.valor)}</dd>
            </div>
            {ajuste.concepto ? (
              <div>
                <dt className="texto-etiqueta">Concepto</dt>
                <dd className="texto-cuerpo">{ajuste.concepto}</dd>
              </div>
            ) : null}
            <div>
              <dt className="texto-etiqueta">Registros</dt>
              <dd className="texto-cuerpo">{ajuste.registros}</dd>
            </div>
            <div>
              <dt className="texto-etiqueta">Observación</dt>
              <dd className="texto-cuerpo">{ajuste.observacion}</dd>
            </div>
            {ajuste.novedad_id ? (
              <div>
                <dt className="texto-etiqueta">Novedad asociada</dt>
                <dd className="texto-cuerpo">#{ajuste.novedad_id}</dd>
              </div>
            ) : null}
          </dl>
        </Seccion>
      )}
    </Pantalla>
  );
}
