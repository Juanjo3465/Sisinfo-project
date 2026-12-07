// Incremento de precios (P2, T7) [API 6], [Figma · Incremento de precios].
// Previsualiza (POST .../previsualizar, sin persistir) y aplica tras confirmar.
import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla, SalirSinGuardar } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  DialogoConfirmacion,
  Seccion,
  Tabla,
  useNotificaciones,
} from '../../components/ui/index.js';
import { formatearFechaLarga, formatearPesos } from '../../formato.js';
import {
  generarClaveIdempotencia,
  useAplicarIncremento,
  useFranjas,
  usePrevisualizarIncremento,
} from './api.js';
import estilos from './Parametros.module.css';

function hoyBogota() {
  return new Intl.DateTimeFormat('fr-CA', { timeZone: 'America/Bogota' }).format(new Date());
}

export function IncrementoPreciosPage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  const navegar = useNavigate();
  const { puede } = useSesion();
  const { notificar } = useNotificaciones();
  const puedeEditar = puede('parametros.editar');

  const [form, setForm] = useState({
    porcentaje: '',
    categoria: '',
    desde: hoyBogota(),
    motivo: '',
  });
  const [guardado, setGuardado] = useState(false);
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});
  const [confirmar, setConfirmar] = useState(false);

  const claveRef = useRef(generarClaveIdempotencia());
  const franjasConsulta = useFranjas();
  const mutPrev = usePrevisualizarIncremento();
  const mutAplicar = useAplicarIncremento();
  const previsualizacion = mutPrev.data;

  useEffect(() => {
    if (guardado) navegar('/hoteleria/parametros');
  }, [guardado, navegar]);

  const nombresFranja = Object.fromEntries(
    (franjasConsulta.data?.elementos ?? []).map((fr) => [fr.id, fr.nombre])
  );

  const set = (k, v) => {
    setForm((p) => ({ ...p, [k]: v }));
    if (k === 'porcentaje' || k === 'categoria' || k === 'desde') {
      mutPrev.reset();
    }
  };

  const cuerpoBase = () => ({
    porcentaje: form.porcentaje,
    categoria: form.categoria || null,
    desde: form.desde,
  });

  const previsualizar = () => {
    setError('');
    setCampos({});
    mutPrev.mutate(cuerpoBase(), {
      onError: (err) => {
        setError(err?.message ?? 'No se pudo previsualizar.');
        setCampos(err?.campos ?? {});
      },
    });
  };

  const aplicar = () => {
    mutAplicar.mutate(
      { ...cuerpoBase(), motivo: form.motivo.trim(), claveIdempotencia: claveRef.current },
      {
        onSuccess: () => {
          claveRef.current = generarClaveIdempotencia();
          notificar({ mensaje: 'Incremento de precios aplicado.' });
          setGuardado(true);
        },
        onError: (err) => {
          setConfirmar(false);
          setError(err?.message ?? 'No se pudo aplicar el incremento.');
          setCampos(err?.campos ?? {});
        },
      }
    );
  };

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual="/hoteleria/parametros"
      horario="NoAplica"
      migas={[{ texto: 'Parámetros del contrato', a: '/hoteleria/parametros' }]}
      destinoVolver="/hoteleria/parametros"
      titulo="Incremento de precios"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <SalirSinGuardar hayCambios={Boolean(form.porcentaje || form.motivo) && !guardado} />
      {!puedeEditar ? (
        <Aviso tipo="Atencion" titulo="No tienes permiso para editar parámetros." />
      ) : (
        <>
          <Seccion titulo="Incremento">
            {error ? <Aviso tipo="Error" titulo={error} /> : null}
            <div className={estilos.rejilla}>
              <CampoTexto
                etiqueta="Porcentaje"
                nombre="porcentaje"
                valor={form.porcentaje}
                alCambiar={(v) => set('porcentaje', v)}
                placeholder="Ej. 5.1"
                mensajeError={campos.porcentaje}
              />
              <div>
                <label htmlFor="inc-cat" className="texto-etiqueta">
                  Aplica a
                </label>
                <select
                  id="inc-cat"
                  value={form.categoria}
                  onChange={(e) => set('categoria', e.target.value)}
                >
                  <option value="">Todo el catálogo</option>
                  <option value="dieta">Dietas de pacientes</option>
                  <option value="menu_medico">Menús de médicos</option>
                  <option value="adicional">Productos de peticiones extra</option>
                </select>
              </div>
              <CampoTexto
                etiqueta="Desde"
                nombre="desde"
                fecha
                valor={form.desde}
                alCambiar={(v) => set('desde', v)}
                mensajeError={campos.desde}
              />
            </div>
            <CampoTexto
              etiqueta="Motivo"
              nombre="motivo"
              valor={form.motivo}
              alCambiar={(v) => set('motivo', v)}
              placeholder="Ej. IPC 2026 certificado por el DANE"
              mensajeError={campos.motivo}
            />
            <div className={estilos.filaAcciones}>
              <Boton
                tipo="Secundario"
                texto={mutPrev.isPending ? 'Calculando…' : 'Previsualizar'}
                alHacerClic={previsualizar}
                deshabilitado={!form.porcentaje || mutPrev.isPending}
              />
            </div>
          </Seccion>

          {previsualizacion ? (
            <Seccion titulo={`Así quedan los precios · ${previsualizacion.total} ítems`}>
              <Tabla
                columnas={[
                  { clave: 'nombre', titulo: 'Ítem' },
                  {
                    clave: 'franja',
                    titulo: 'Franja',
                    render: (f) =>
                      f.franja_id == null
                        ? 'Costo único'
                        : (nombresFranja[f.franja_id] ?? `Franja #${f.franja_id}`),
                  },
                  {
                    clave: 'cambio',
                    titulo: 'Precio',
                    render: (f) => (
                      <span>
                        {formatearPesos(f.costo_actual)}
                        <span className={estilos.flecha}>→</span>
                        {formatearPesos(f.costo_nuevo)}
                      </span>
                    ),
                  },
                ]}
                filas={previsualizacion.elementos.map((e, i) => ({
                  ...e,
                  id: `${e.menu_dieta_id}-${e.franja_id ?? 'u'}-${i}`,
                }))}
                mapearAMovil={(f) => ({
                  titulo: `${f.nombre} · ${f.franja_id == null ? 'Costo único' : (nombresFranja[f.franja_id] ?? `Franja #${f.franja_id}`)}`,
                  subtitulo: `${formatearPesos(f.costo_actual)} → ${formatearPesos(f.costo_nuevo)}`,
                })}
              />
              <Aviso
                tipo="Info"
                titulo={`Se crean ${previsualizacion.total} precios nuevos desde el ${formatearFechaLarga(form.desde)}`}
              >
                Los precios anteriores quedan con fecha de fin el día anterior; lo ya servido no
                cambia.
              </Aviso>
              <div className={estilos.filaAcciones}>
                <Boton
                  tipo="Primario"
                  texto="Aplicar incremento"
                  alHacerClic={() => setConfirmar(true)}
                  deshabilitado={!form.motivo.trim()}
                  notaDeshabilitado={
                    !form.motivo.trim() ? 'Escribe el motivo para aplicar' : undefined
                  }
                />
              </div>
            </Seccion>
          ) : null}

          <DialogoConfirmacion
            abierto={confirmar}
            titulo="Aplicar incremento de precios"
            mensaje={`Se crearán ${previsualizacion?.total ?? ''} precios nuevos desde el ${formatearFechaLarga(form.desde)}. Esta acción queda registrada.`}
            textoConfirmar={mutAplicar.isPending ? 'Aplicando…' : 'Aplicar incremento'}
            tipoConfirmar="Primario"
            alCancelar={() => setConfirmar(false)}
            alConfirmar={aplicar}
          />
        </>
      )}
    </Pantalla>
  );
}
