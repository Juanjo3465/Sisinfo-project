// Configuración · Reglas de franjas (P2, T8) [API 6], [SUP S-27].
// Exclusiva del líder de Nutrición: corte y ventana de dietas de las franjas de
// pacientes (POST /franjas/{id}/reglas) y parámetros de peticiones extra
// (PATCH /configuracion/{clave} de B1).
import { useRef, useState } from 'react';
import { Link } from 'react-router';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  DialogoConfirmacion,
  Tabla,
  useEstadoDeConsulta,
  useNotificaciones,
} from '../../components/ui/index.js';
import { formatearFechaLarga } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import { generarClaveIdempotencia, useFranjas, useRegistrarRegla, useReglasFranja } from './api.js';
import estilos from './Parametros.module.css';

function hoyBogota() {
  return new Intl.DateTimeFormat('fr-CA', { timeZone: 'America/Bogota' }).format(new Date());
}

export function ReglasFranjasPage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  const { puede } = useSesion();
  const puedeEditarReglas = puede('franjas.reglas_editar');
  const puedeEditarConfig = puede('configuracion.editar_nutricion');

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      slotCampana={<Campana rolBase={rolBase} />}
      rutaActual="/nutricion/configuracion"
      horario="NoAplica"
      titulo="Configuración"
      subtitulo="Reglas de Nutrición clínica"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <div className={estilos.accionesFila}>
        <Link to="/nutricion/configuracion/equivalencias">Equivalencias de dietas</Link>
        <Link to="/nutricion/configuracion/prioridad">Prioridad de dietas</Link>
      </div>
      <ReglasFranjas puedeEditar={puedeEditarReglas} />
      <PeticionesExtraConfig puedeEditar={puedeEditarConfig} />
    </Pantalla>
  );
}

function ReglasFranjas({ puedeEditar }) {
  const consulta = useFranjas();
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos,
    tituloVacio: 'Sin franjas',
  });
  const [reglaDe, setReglaDe] = useState(null);

  const franjasPacientes = (consulta.data?.elementos ?? []).filter(
    (f) => f.tipo === 'normal' && (f.aplica_a === 'pacientes' || f.aplica_a === 'ambos')
  );

  return (
    <>
      <h3 className={`texto-titulo ${estilos.grupoCategoria}`}>Corte y ventana de dietas</h3>
      {!estado.listo ? (
        estado.elemento
      ) : (
        <Tabla
          columnas={[
            { clave: 'nombre', titulo: 'Franja' },
            {
              clave: 'horario',
              titulo: 'Horario (hotelería)',
              render: (f) => `${f.desde} a ${f.hasta}`,
            },
            {
              clave: 'corte',
              titulo: 'Corte',
              render: (f) => (f.corte ? `antes · ${f.corte}` : '—'),
            },
            {
              clave: 'ventana',
              titulo: 'Dietas después de la franja',
              render: (f) =>
                f.ventana_dietas_hasta ? `hasta ${f.ventana_dietas_hasta}` : 'Hasta el fin',
            },
            puedeEditar
              ? {
                  clave: 'acciones',
                  titulo: 'Acciones',
                  render: (f) => (
                    <Boton tipo="Secundario" texto="Editar" alHacerClic={() => setReglaDe(f)} />
                  ),
                }
              : null,
          ].filter(Boolean)}
          filas={franjasPacientes}
          mapearAMovil={(f) => ({
            titulo: f.nombre,
            subtitulo: `${f.desde} a ${f.hasta}${f.corte ? ` · corte ${f.corte}` : ''}`,
          })}
        />
      )}
      {reglaDe ? <DialogoNuevaRegla franja={reglaDe} alCerrar={() => setReglaDe(null)} /> : null}
    </>
  );
}

function DialogoNuevaRegla({ franja, alCerrar }) {
  const { notificar } = useNotificaciones();
  const historial = useReglasFranja(franja.id);
  const mut = useRegistrarRegla(franja.id);
  const claveRef = useRef(generarClaveIdempotencia());
  const [form, setForm] = useState(null);
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});

  const primera = historial.data?.elementos?.[0];
  const base = () => ({
    antelacion_corte_min: String(primera?.antelacion_corte_min ?? 30),
    ventana_dietas_min: String(primera?.ventana_dietas_min ?? 0),
    vigente_desde: hoyBogota(),
    motivo: '',
  });
  const f = form ?? base();
  const set = (k, v) => setForm((p) => ({ ...(p ?? base()), [k]: v }));

  const guardar = () => {
    setError('');
    setCampos({});
    mut.mutate(
      {
        antelacion_corte_min: Number(f.antelacion_corte_min),
        ventana_dietas_min: Number(f.ventana_dietas_min),
        vigente_desde: f.vigente_desde,
        motivo: f.motivo.trim(),
        claveIdempotencia: claveRef.current,
      },
      {
        onSuccess: () => {
          claveRef.current = generarClaveIdempotencia();
          notificar({ mensaje: 'Regla guardada.' });
          alCerrar();
        },
        onError: (err) => {
          setError(err?.message ?? 'No se pudo guardar la regla.');
          setCampos(err?.campos ?? {});
        },
      }
    );
  };

  return (
    <DialogoConfirmacion
      abierto
      titulo={`Editar reglas · ${franja.nombre}`}
      textoConfirmar={mut.isPending ? 'Guardando…' : 'Guardar'}
      alCancelar={alCerrar}
      alConfirmar={guardar}
    >
      <div className={estilos.formulario}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        <div className={estilos.rejilla}>
          <CampoTexto
            etiqueta="Corte (minutos antes)"
            nombre="corte"
            valor={f.antelacion_corte_min}
            alCambiar={(v) => set('antelacion_corte_min', v)}
            mensajeError={campos.antelacion_corte_min}
          />
          <CampoTexto
            etiqueta="Ventana de dietas (minutos después)"
            nombre="ventana"
            valor={f.ventana_dietas_min}
            alCambiar={(v) => set('ventana_dietas_min', v)}
            mensajeError={campos.ventana_dietas_min}
          />
        </div>
        <CampoTexto
          etiqueta="Vigente desde"
          nombre="vigente_desde"
          fecha
          valor={f.vigente_desde}
          alCambiar={(v) => set('vigente_desde', v)}
          mensajeError={campos.vigente_desde}
        />
        <CampoTexto
          etiqueta="Motivo"
          nombre="motivo"
          valor={f.motivo}
          alCambiar={(v) => set('motivo', v)}
          mensajeError={campos.motivo}
        />
        {historial.data?.elementos?.length ? (
          <div>
            <strong className="texto-etiqueta">Historial de reglas</strong>
            <table className={estilos.tablaComparativa}>
              <thead>
                <tr>
                  <th>Corte</th>
                  <th>Ventana</th>
                  <th>Desde</th>
                  <th>Motivo</th>
                </tr>
              </thead>
              <tbody>
                {historial.data.elementos.map((r) => (
                  <tr key={r.id}>
                    <td>{r.antelacion_corte_min} min</td>
                    <td>{r.ventana_dietas_min} min</td>
                    <td>{formatearFechaLarga(r.vigente_desde)}</td>
                    <td>{r.motivo}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : null}
      </div>
    </DialogoConfirmacion>
  );
}

// Parámetros de peticiones extra (claves de /configuracion de B1, S-16/S-27).
const CLAVES_PETICIONES = [
  { clave: 'peticiones_antelacion_min', etiqueta: 'Modificar o cancelar una petición (min antes)' },
  {
    clave: 'muchas_peticiones_umbral',
    etiqueta: 'Novedad «muchas peticiones» (productos distintos)',
  },
];

function PeticionesExtraConfig({ puedeEditar }) {
  const qc = useQueryClient();
  const consulta = useQuery({
    queryKey: ['configuracion'],
    queryFn: () => api('/configuracion'),
  });
  const [edita, setEdita] = useState(null);

  const porClave = Object.fromEntries((consulta.data?.elementos ?? []).map((e) => [e.clave, e]));

  const mut = useMutation({
    mutationFn: ({ clave, valor, motivo, version }) =>
      api(`/configuracion/${clave}`, { metodo: 'PATCH', cuerpo: { valor, motivo, version } }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['configuracion'] });
      setEdita(null);
    },
    onError: (err) => {
      if (err?.codigo === 'cambio_concurrente') {
        qc.invalidateQueries({ queryKey: ['configuracion'] });
      }
    },
  });

  return (
    <>
      <h3 className={`texto-titulo ${estilos.grupoCategoria}`}>Peticiones extra</h3>
      <Tabla
        columnas={[
          { clave: 'etiqueta', titulo: 'Regla' },
          { clave: 'valor', titulo: 'Valor', render: (f) => porClave[f.clave]?.valor ?? '—' },
          puedeEditar
            ? {
                clave: 'acciones',
                titulo: 'Acciones',
                render: (f) =>
                  porClave[f.clave] ? (
                    <Boton tipo="Secundario" texto="Editar" alHacerClic={() => setEdita(f.clave)} />
                  ) : null,
              }
            : null,
        ].filter(Boolean)}
        filas={CLAVES_PETICIONES.map((c) => ({ ...c, id: c.clave }))}
        mapearAMovil={(f) => ({ titulo: f.etiqueta, subtitulo: porClave[f.clave]?.valor ?? '—' })}
      />
      {edita ? (
        <DialogoEditarParam
          param={porClave[edita]}
          etiqueta={CLAVES_PETICIONES.find((c) => c.clave === edita)?.etiqueta}
          mut={mut}
          alCerrar={() => setEdita(null)}
        />
      ) : null}
    </>
  );
}

function DialogoEditarParam({ param, etiqueta, mut, alCerrar }) {
  const { notificar } = useNotificaciones();
  const [valor, setValor] = useState(String(param?.valor ?? ''));
  const [motivo, setMotivo] = useState('');
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});

  const guardar = () => {
    setError('');
    setCampos({});
    mut.mutate(
      { clave: param.clave, valor, motivo: motivo.trim(), version: param.version },
      {
        onSuccess: () => notificar({ mensaje: 'Parámetro actualizado.' }),
        onError: (err) => {
          setError(err?.message ?? 'No se pudo guardar.');
          setCampos(err?.campos ?? {});
        },
      }
    );
  };

  return (
    <DialogoConfirmacion
      abierto
      titulo={`Editar · ${etiqueta}`}
      textoConfirmar={mut.isPending ? 'Guardando…' : 'Guardar'}
      alCancelar={alCerrar}
      alConfirmar={guardar}
    >
      <div className={estilos.formulario}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        <CampoTexto
          etiqueta="Valor"
          nombre="valor"
          valor={valor}
          alCambiar={setValor}
          mensajeError={campos.valor}
        />
        <CampoTexto
          etiqueta="Motivo"
          nombre="motivo"
          valor={motivo}
          alCambiar={setMotivo}
          mensajeError={campos.motivo}
        />
      </div>
    </DialogoConfirmacion>
  );
}
