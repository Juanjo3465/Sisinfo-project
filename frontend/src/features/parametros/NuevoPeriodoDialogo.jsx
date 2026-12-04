// Diálogo reutilizable «Nuevo periodo» (P2, T8) [API 6]. P9/P10 lo montan en
// Periodos de liquidación; P2 expone los endpoints GET/POST /periodos y este diálogo.
import { useState } from 'react';
import { Aviso, CampoTexto, DialogoConfirmacion } from '../../components/ui/index.js';
import { useAbrirPeriodo } from './api.js';

function hoyBogota() {
  return new Intl.DateTimeFormat('fr-CA', { timeZone: 'America/Bogota' }).format(new Date());
}

export function NuevoPeriodoDialogo({ abierto, alCerrar, alCreado }) {
  const mut = useAbrirPeriodo();
  const [form, setForm] = useState({ desde: hoyBogota(), hasta: '', observacion: '' });
  const set = (k, v) => setForm((p) => ({ ...p, [k]: v }));
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});

  const guardar = () => {
    setError('');
    setCampos({});
    mut.mutate(
      {
        desde: form.desde,
        hasta: form.hasta,
        observacion: form.observacion.trim() || null,
      },
      {
        onSuccess: (creado) => {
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
      abierto={abierto}
      titulo="Nuevo periodo de liquidación"
      textoConfirmar={mut.isPending ? 'Abriendo…' : 'Abrir periodo'}
      alCancelar={alCerrar}
      alConfirmar={guardar}
    >
      <div style={{ display: 'flex', flexDirection: 'column', gap: 'var(--espacio-16, 16px)' }}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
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
