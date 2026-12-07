// Diálogo reutilizable «Nuevo periodo» (P2, T8) [API 6]. P9/P10 lo montan en
// Periodos de liquidación; P2 expone los endpoints GET/POST /periodos y este diálogo.
import { useRef, useState } from 'react';
import {
  Aviso,
  CampoTexto,
  DialogoConfirmacion,
  useNotificaciones,
} from '../../components/ui/index.js';
import { generarClaveIdempotencia, useAbrirPeriodo } from './api.js';
import estilos from './Parametros.module.css';

function hoyBogota() {
  return new Intl.DateTimeFormat('fr-CA', { timeZone: 'America/Bogota' }).format(new Date());
}

const estadoInicial = () => ({
  tipo: '',
  nombre: '',
  desde: hoyBogota(),
  hasta: '',
  observacion: '',
});

export function NuevoPeriodoDialogo({ abierto, alCerrar, alCreado }) {
  if (!abierto) return null;
  return <NuevoPeriodoContenido alCerrar={alCerrar} alCreado={alCreado} />;
}

function NuevoPeriodoContenido({ alCerrar, alCreado }) {
  const { notificar } = useNotificaciones();
  const mut = useAbrirPeriodo();
  const claveRef = useRef(generarClaveIdempotencia());
  const [form, setForm] = useState(estadoInicial);
  const set = (k, v) => setForm((p) => ({ ...p, [k]: v }));
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});

  const guardar = () => {
    setError('');
    setCampos({});
    mut.mutate(
      {
        tipo: form.tipo || null,
        nombre: form.nombre.trim() || null,
        desde: form.desde,
        hasta: form.hasta,
        observacion: form.observacion.trim() || null,
        claveIdempotencia: claveRef.current,
      },
      {
        onSuccess: (creado) => {
          claveRef.current = generarClaveIdempotencia();
          notificar({ mensaje: 'Periodo abierto.' });
          alCreado?.(creado);
          alCerrar();
        },
        onError: (err) => {
          setError(err?.message ?? 'No se pudo abrir el periodo.');
          setCampos(err?.campos ?? {});
        },
      }
    );
  };

  return (
    <DialogoConfirmacion
      abierto
      titulo="Nuevo periodo de liquidación"
      textoConfirmar={mut.isPending ? 'Abriendo…' : 'Abrir periodo'}
      alCancelar={alCerrar}
      alConfirmar={guardar}
    >
      <div className={estilos.formulario}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        <div>
          <label htmlFor="periodo-tipo" className="texto-etiqueta">
            Tipo de periodo
          </label>
          <select
            id="periodo-tipo"
            value={form.tipo}
            onChange={(e) => set('tipo', e.target.value)}
          >
            <option value="">Predeterminado</option>
            <option value="mensual">Mensual</option>
            <option value="quincenal">Quincenal</option>
            <option value="especial">Especial</option>
          </select>
        </div>
        <CampoTexto
          etiqueta="Nombre"
          nombre="nombre"
          valor={form.nombre}
          alCambiar={(v) => set('nombre', v)}
          placeholder="Opcional (se genera automáticamente)"
          opcional
          mensajeError={campos.nombre}
        />
        <CampoTexto
          etiqueta="Desde"
          nombre="desde"
          fecha
          valor={form.desde}
          alCambiar={(v) => set('desde', v)}
          mensajeError={campos.desde}
        />
        <CampoTexto
          etiqueta="Hasta"
          nombre="hasta"
          fecha
          valor={form.hasta}
          alCambiar={(v) => set('hasta', v)}
          mensajeError={campos.hasta}
        />
        <CampoTexto
          etiqueta="Observación"
          nombre="observacion"
          valor={form.observacion}
          alCambiar={(v) => set('observacion', v)}
          opcional
        />
      </div>
    </DialogoConfirmacion>
  );
}
