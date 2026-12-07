// Pestaña «Franjas» de Parámetros del contrato (P2, T8) [API 6].
// Lista las franjas del día (normales con horario y corte; intermedias como
// referencia no editable). El horario lo registra el líder de hotelería; el corte
// lo define Nutrición (se muestra, no se edita aquí).
import { useRef, useState } from 'react';
import {
  Aviso,
  Boton,
  CampoTexto,
  DialogoConfirmacion,
  Tabla,
  useEstadoDeConsulta,
  useNotificaciones,
} from '../../components/ui/index.js';
import {
  generarClaveIdempotencia,
  useCrearFranja,
  useEditarFranja,
  useFranjas,
  useRegistrarHorario,
} from './api.js';
import estilos from './Parametros.module.css';

function hoyBogota() {
  return new Intl.DateTimeFormat('fr-CA', { timeZone: 'America/Bogota' }).format(new Date());
}

export function FranjasTab({ puedeEditar }) {
  const consulta = useFranjas(undefined, puedeEditar);
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos || d.elementos.length === 0,
    tituloVacio: 'Sin franjas configuradas',
  });
  const [nueva, setNueva] = useState(false);
  const [editarDe, setEditarDe] = useState(null);
  const [horarioDe, setHorarioDe] = useState(null);

  const elementos = consulta.data?.elementos ?? [];
  const pacientes = elementos.filter(
    (f) => f.tipo === 'normal' && (f.aplica_a === 'pacientes' || f.aplica_a === 'ambos')
  );
  const medicos = elementos.filter((f) => f.tipo === 'normal' && f.aplica_a === 'medicos');
  const intermedias = elementos.filter((f) => f.tipo === 'intermedia');

  const accionesFranja = (f) => (
    <span className={estilos.filaAcciones}>
      <Boton tipo="Secundario" texto="Editar franja" alHacerClic={() => setEditarDe(f)} />
      <Boton tipo="Secundario" texto="Editar horario" alHacerClic={() => setHorarioDe(f)} />
    </span>
  );

  const columnasPacientes = [
    {
      clave: 'nombre',
      titulo: 'Franja',
      render: (f) => (f.activa === false ? `${f.nombre} (Inactiva)` : f.nombre),
    },
    { clave: 'horario', titulo: 'Horario', render: (f) => `${f.desde} a ${f.hasta}` },
    {
      clave: 'corte',
      titulo: 'Corte (lo define Nutrición)',
      render: (f) => f.corte ?? '—',
    },
    {
      clave: 'ventana',
      titulo: 'Dietas después de la franja',
      render: (f) => (f.ventana_dietas_hasta ? `Hasta ${f.ventana_dietas_hasta}` : '—'),
    },
    puedeEditar
      ? {
          clave: 'acciones',
          titulo: 'Acciones',
          render: accionesFranja,
        }
      : null,
  ].filter(Boolean);

  const columnasMedicos = columnasPacientes.filter(
    (c) => c.clave !== 'corte' && c.clave !== 'ventana'
  );

  return (
    <>
      {!estado.listo ? (
        estado.elemento
      ) : (
        <>
          <h3 className={`texto-titulo ${estilos.grupoCategoria}`}>Pacientes</h3>
          <Tabla
            columnas={columnasPacientes}
            filas={pacientes}
            mapearAMovil={(f) => ({
              titulo: f.activa === false ? `${f.nombre} (Inactiva)` : f.nombre,
              subtitulo: `${f.desde} a ${f.hasta}${f.corte ? ` · corte ${f.corte}` : ''}`,
              accion: puedeEditar ? accionesFranja(f) : null,
            })}
          />

          <h3 className={`texto-titulo ${estilos.grupoCategoria}`}>
            Médicos residentes e internos
          </h3>
          <Tabla
            columnas={columnasMedicos}
            filas={medicos}
            mapearAMovil={(f) => ({
              titulo: f.activa === false ? `${f.nombre} (Inactiva)` : f.nombre,
              subtitulo: `${f.desde} a ${f.hasta}`,
              accion: puedeEditar ? accionesFranja(f) : null,
            })}
          />

          {intermedias.length ? (
            <>
              <h3 className={`texto-titulo ${estilos.grupoCategoria}`}>
                Franjas intermedias (generadas por el sistema)
              </h3>
              <Tabla
                columnas={[
                  { clave: 'nombre', titulo: 'Franja' },
                  { clave: 'horario', titulo: 'Horario', render: (f) => `${f.desde} a ${f.hasta}` },
                ]}
                filas={intermedias}
                mapearAMovil={(f) => ({ titulo: f.nombre, subtitulo: `${f.desde} a ${f.hasta}` })}
              />
            </>
          ) : null}

          {puedeEditar ? (
            <div className={estilos.filaAcciones}>
              <Boton tipo="Primario" texto="Nueva franja" alHacerClic={() => setNueva(true)} />
            </div>
          ) : null}
        </>
      )}

      {nueva ? <DialogoNuevaFranja alCerrar={() => setNueva(false)} /> : null}
      {editarDe ? (
        <DialogoEditarFranja franja={editarDe} alCerrar={() => setEditarDe(null)} />
      ) : null}
      {horarioDe ? (
        <DialogoNuevoHorario franja={horarioDe} alCerrar={() => setHorarioDe(null)} />
      ) : null}
    </>
  );
}

function DialogoNuevaFranja({ alCerrar }) {
  const { notificar } = useNotificaciones();
  const mut = useCrearFranja();
  const claveRef = useRef(generarClaveIdempotencia());
  const [form, setForm] = useState({
    nombre: '',
    aplica_a: 'pacientes',
    desde: '',
    hasta: '',
    vigente_desde: hoyBogota(),
    motivo: '',
  });
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});
  const set = (k, v) => setForm((p) => ({ ...p, [k]: v }));

  const guardar = () => {
    setError('');
    setCampos({});
    mut.mutate(
      { ...form, claveIdempotencia: claveRef.current },
      {
        onSuccess: () => {
          claveRef.current = generarClaveIdempotencia();
          notificar({ mensaje: 'Franja creada.' });
          alCerrar();
        },
        onError: (err) => {
          setError(err?.message ?? 'No se pudo crear la franja.');
          setCampos(err?.campos ?? {});
        },
      }
    );
  };

  return (
    <DialogoConfirmacion
      abierto
      titulo="Nueva franja"
      textoConfirmar={mut.isPending ? 'Guardando…' : 'Guardar'}
      alCancelar={alCerrar}
      alConfirmar={guardar}
    >
      <div className={estilos.formulario}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        <CampoTexto
          etiqueta="Nombre"
          nombre="nombre"
          valor={form.nombre}
          alCambiar={(v) => set('nombre', v)}
          mensajeError={campos.nombre}
        />
        <div>
          <label htmlFor="franja-aplica" className="texto-etiqueta">
            Aplica a
          </label>
          <select
            id="franja-aplica"
            value={form.aplica_a}
            onChange={(e) => set('aplica_a', e.target.value)}
          >
            <option value="pacientes">Pacientes</option>
            <option value="medicos">Médicos</option>
            <option value="ambos">Ambos</option>
          </select>
        </div>
        <div className={estilos.rejilla}>
          <CampoTexto
            etiqueta="Desde"
            nombre="desde"
            tipo="time"
            valor={form.desde}
            alCambiar={(v) => set('desde', v)}
            mensajeError={campos.desde}
          />
          <CampoTexto
            etiqueta="Hasta"
            nombre="hasta"
            tipo="time"
            valor={form.hasta}
            alCambiar={(v) => set('hasta', v)}
            mensajeError={campos.hasta}
          />
        </div>
        <CampoTexto
          etiqueta="Vigente desde"
          nombre="vigente_desde"
          fecha
          valor={form.vigente_desde}
          alCambiar={(v) => set('vigente_desde', v)}
        />
        <CampoTexto
          etiqueta="Motivo"
          nombre="motivo"
          valor={form.motivo}
          alCambiar={(v) => set('motivo', v)}
          placeholder="Ej. Otrosí n.º 1"
          mensajeError={campos.motivo}
        />
      </div>
    </DialogoConfirmacion>
  );
}

function DialogoEditarFranja({ franja, alCerrar }) {
  const { notificar } = useNotificaciones();
  const mut = useEditarFranja(franja.id);
  const [form, setForm] = useState({
    nombre: franja.nombre ?? '',
    aplica_a: franja.aplica_a ?? 'pacientes',
    orden: String(franja.orden ?? 1),
    activa: franja.activa ?? true,
    motivo: '',
  });
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});
  const set = (k, v) => setForm((p) => ({ ...p, [k]: v }));

  const guardar = () => {
    setError('');
    setCampos({});
    mut.mutate(
      {
        nombre: form.nombre.trim(),
        aplica_a: form.aplica_a,
        orden: Number(form.orden),
        activa: form.activa,
        version: franja.version,
        motivo: form.motivo.trim(),
      },
      {
        onSuccess: () => {
          notificar({ mensaje: 'Franja actualizada.' });
          alCerrar();
        },
        onError: (err) => {
          setError(err?.message ?? 'No se pudo editar la franja.');
          setCampos(err?.campos ?? {});
        },
      }
    );
  };

  return (
    <DialogoConfirmacion
      abierto
      titulo={`Editar franja · ${franja.nombre}`}
      textoConfirmar={mut.isPending ? 'Guardando…' : 'Guardar'}
      alCancelar={alCerrar}
      alConfirmar={guardar}
    >
      <div className={estilos.formulario}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        <CampoTexto
          etiqueta="Nombre"
          nombre="nombre"
          valor={form.nombre}
          alCambiar={(v) => set('nombre', v)}
          mensajeError={campos.nombre}
        />
        <div className={estilos.rejilla}>
          <div>
            <label htmlFor="editar-franja-aplica" className="texto-etiqueta">
              Aplica a
            </label>
            <select
              id="editar-franja-aplica"
              value={form.aplica_a}
              onChange={(e) => set('aplica_a', e.target.value)}
            >
              <option value="pacientes">Pacientes</option>
              <option value="medicos">Médicos</option>
              <option value="ambos">Ambos</option>
            </select>
          </div>
          <CampoTexto
            etiqueta="Orden"
            nombre="orden"
            valor={form.orden}
            alCambiar={(v) => set('orden', v)}
            mensajeError={campos.orden}
          />
        </div>
        <label>
          <input
            type="checkbox"
            checked={form.activa}
            onChange={(e) => set('activa', e.target.checked)}
          />{' '}
          Franja activa
        </label>
        <CampoTexto
          etiqueta="Motivo"
          nombre="motivo"
          valor={form.motivo}
          alCambiar={(v) => set('motivo', v)}
          mensajeError={campos.motivo}
        />
      </div>
    </DialogoConfirmacion>
  );
}

function DialogoNuevoHorario({ franja, alCerrar }) {
  const { notificar } = useNotificaciones();
  const mut = useRegistrarHorario(franja.id);
  const claveRef = useRef(generarClaveIdempotencia());
  const [form, setForm] = useState({
    desde: franja.desde ?? '',
    hasta: franja.hasta ?? '',
    vigente_desde: hoyBogota(),
    motivo: '',
  });
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});
  const set = (k, v) => setForm((p) => ({ ...p, [k]: v }));

  const guardar = () => {
    setError('');
    setCampos({});
    mut.mutate(
      { ...form, claveIdempotencia: claveRef.current },
      {
        onSuccess: () => {
          claveRef.current = generarClaveIdempotencia();
          notificar({ mensaje: 'Horario registrado.' });
          alCerrar();
        },
        onError: (err) => {
          setError(err?.message ?? 'No se pudo registrar el horario.');
          setCampos(err?.campos ?? {});
        },
      }
    );
  };

  return (
    <DialogoConfirmacion
      abierto
      titulo={`Editar horario · ${franja.nombre}`}
      textoConfirmar={mut.isPending ? 'Guardando…' : 'Guardar horario'}
      alCancelar={alCerrar}
      alConfirmar={guardar}
    >
      <div className={estilos.formulario}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        <div className={estilos.rejilla}>
          <CampoTexto
            etiqueta="Desde"
            nombre="desde"
            tipo="time"
            valor={form.desde}
            alCambiar={(v) => set('desde', v)}
            mensajeError={campos.desde}
          />
          <CampoTexto
            etiqueta="Hasta"
            nombre="hasta"
            tipo="time"
            valor={form.hasta}
            alCambiar={(v) => set('hasta', v)}
            mensajeError={campos.hasta}
          />
        </div>
        <CampoTexto
          etiqueta="Vigente desde"
          nombre="vigente_desde"
          fecha
          valor={form.vigente_desde}
          alCambiar={(v) => set('vigente_desde', v)}
          mensajeError={campos.vigente_desde}
        />
        <CampoTexto
          etiqueta="Motivo"
          nombre="motivo"
          valor={form.motivo}
          alCambiar={(v) => set('motivo', v)}
          mensajeError={campos.motivo}
        />
      </div>
    </DialogoConfirmacion>
  );
}
