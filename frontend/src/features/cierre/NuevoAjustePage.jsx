// Nuevo ajuste (P9, T6) [API 12], S-26. Soporta valor/anadir/anular/modificar con
// previsualización antes de registrar.
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Pantalla, SalirSinGuardar } from '../../components/layout/index.js';
import { Aviso, Boton, CampoTexto, Seccion } from '../../components/ui/index.js';
import { formatearPesos } from '../../formato.js';
import { usePrevisualizarAjuste, useRegistrarAjuste } from './api.js';
import estilos from './Cierre.module.css';

export function NuevoAjustePage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  const navegar = useNavigate();
  const prev = usePrevisualizarAjuste();
  const registrar = useRegistrarAjuste();

  const [form, setForm] = useState({
    periodo_id: '',
    accion: 'valor',
    concepto: 'otro',
    valor: '',
    observacion: '',
  });
  const set = (k, v) => setForm((p) => ({ ...p, [k]: v }));
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});

  const esValor = form.accion === 'valor';

  const cuerpo = () => {
    const base = {
      periodo_id: Number(form.periodo_id),
      accion: form.accion,
      observacion: form.observacion.trim(),
    };
    if (esValor) {
      base.concepto = form.concepto;
      base.valor = form.valor;
    } else {
      base.registros = [];
    }
    return base;
  };

  const previsualizar = () => {
    setError('');
    setCampos({});
    if (!form.periodo_id) {
      setCampos({ periodo_id: 'Indica el periodo.' });
      return;
    }
    prev.mutate(cuerpo(), {
      onError: (e) => {
        setError(e?.message ?? 'No se pudo previsualizar.');
        setCampos(e?.campos ?? {});
      },
    });
  };

  const guardar = () => {
    setError('');
    setCampos({});
    if (!form.observacion.trim()) {
      setCampos({ observacion: 'La observación es obligatoria.' });
      return;
    }
    registrar.mutate(cuerpo(), {
      onSuccess: () => navegar('/hoteleria/historiales/ajustes'),
      onError: (e) => {
        setError(e?.message ?? 'No se pudo registrar el ajuste.');
        setCampos(e?.campos ?? {});
      },
    });
  };

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual="/hoteleria/historiales/ajustes"
      horario="NoAplica"
      migas={[{ texto: 'Historial de ajustes', a: '/hoteleria/historiales/ajustes' }]}
      destinoVolver="/hoteleria/historiales/ajustes"
      titulo="Nuevo ajuste"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <SalirSinGuardar hayCambios={Boolean(form.valor || form.observacion || form.periodo_id)} />
      <Seccion titulo="Ajuste">
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        <div className={estilos.rejilla}>
          <CampoTexto
            etiqueta="Periodo (id)"
            nombre="periodo_id"
            valor={form.periodo_id}
            alCambiar={(v) => set('periodo_id', v)}
            mensajeError={campos.periodo_id}
          />
          <div>
            <label htmlFor="aj-accion" className="texto-etiqueta">
              Acción
            </label>
            <select
              id="aj-accion"
              value={form.accion}
              onChange={(e) => set('accion', e.target.value)}
            >
              <option value="valor">Valor (monto directo)</option>
              <option value="anadir">Añadir registros</option>
              <option value="anular">Anular registros</option>
              <option value="modificar">Modificar registros</option>
            </select>
          </div>
        </div>

        {esValor ? (
          <div className={estilos.rejilla}>
            <CampoTexto
              etiqueta="Monto (positivo o negativo)"
              nombre="valor"
              valor={form.valor}
              alCambiar={(v) => set('valor', v)}
              placeholder="Ej. -50000.00000"
              mensajeError={campos.valor}
            />
            <div>
              <label htmlFor="aj-concepto" className="texto-etiqueta">
                Concepto
              </label>
              <select
                id="aj-concepto"
                value={form.concepto}
                onChange={(e) => set('concepto', e.target.value)}
              >
                <option value="dieta">Dieta</option>
                <option value="adicional">Adicional</option>
                <option value="menu_medico">Menú de médicos</option>
                <option value="otro">Otro</option>
              </select>
            </div>
          </div>
        ) : (
          <Aviso tipo="Info" titulo="Registros">
            Las acciones sobre registros se detallan al integrarse programación, peticiones y
            envíos. Por ahora registra el ajuste con su observación.
          </Aviso>
        )}

        <CampoTexto
          etiqueta="Observación"
          nombre="observacion"
          valor={form.observacion}
          alCambiar={(v) => set('observacion', v)}
          mensajeError={campos.observacion}
        />

        <div className={estilos.filaAcciones}>
          <Boton
            tipo="Secundario"
            texto={prev.isPending ? 'Calculando…' : 'Previsualizar'}
            alHacerClic={previsualizar}
            deshabilitado={prev.isPending}
          />
          <Boton
            tipo="Primario"
            texto={registrar.isPending ? 'Registrando…' : 'Registrar ajuste'}
            alHacerClic={guardar}
            deshabilitado={registrar.isPending}
          />
        </div>

        {prev.data ? (
          <Aviso tipo="Info" titulo="Impacto estimado">
            {`Valor: ${formatearPesos(prev.data.valor)}`}
            {prev.data.detalle ? ` · ${prev.data.detalle}` : ''}
          </Aviso>
        ) : null}
      </Seccion>
    </Pantalla>
  );
}
