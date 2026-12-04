// Nueva / Editar dieta o menú (P2, T7) [API 6], [Figma · Nueva dieta o menú].
import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla, SalirSinGuardar } from '../../components/layout/index.js';
import { Aviso, Boton, CampoTexto, Seccion } from '../../components/ui/index.js';
import { useCrearMenuDieta, useEditarMenuDieta, useFranjas, useMenusDietas } from './api.js';
import estilos from './Parametros.module.css';

const CATEGORIAS = [
  { valor: 'dieta', texto: 'Dieta de pacientes' },
  { valor: 'menu_medico', texto: 'Menú de médicos' },
  { valor: 'adicional', texto: 'Producto de peticiones extra' },
];

function hoyBogota() {
  return new Intl.DateTimeFormat('fr-CA', { timeZone: 'America/Bogota' }).format(new Date());
}

export function NuevaEditarMenuPage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  const { id } = useParams();
  const esNuevo = !id || id === 'nuevo';
  const navegar = useNavigate();
  const { puede } = useSesion();
  const puedeEditar = puede('parametros.editar');

  const catalogo = useMenusDietas();
  const franjasConsulta = useFranjas();
  const mutCrear = useCrearMenuDieta();
  const itemActual = esNuevo
    ? null
    : (catalogo.data?.elementos ?? []).find((e) => String(e.id) === String(id));
  const mutEditar = useEditarMenuDieta(id);

  const [form, setForm] = useState(null);
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});
  const set = (k, v) => setForm((p) => ({ ...(p ?? base()), [k]: v }));

  function base() {
    if (itemActual) {
      return {
        categoria: itemActual.categoria,
        nombre: itemActual.nombre,
        codigo: itemActual.codigo ?? '',
        descripcion: itemActual.descripcion ?? '',
        cantidad_maxima: itemActual.cantidad_maxima ?? '',
        sin_servicio: itemActual.sin_servicio,
        disponible_desde: itemActual.disponible_desde,
        motivo: '',
        costoUnico: itemActual.costos?.[0]?.valor ?? '',
        franjasCosto: {},
      };
    }
    return {
      categoria: 'dieta',
      nombre: '',
      codigo: '',
      descripcion: '',
      cantidad_maxima: '',
      sin_servicio: false,
      disponible_desde: hoyBogota(),
      motivo: '',
      costoUnico: '',
      franjasCosto: {},
    };
  }

  const f = form ?? base();
  const esAdicional = f.categoria === 'adicional';
  const franjasPacientes = (franjasConsulta.data?.elementos ?? []).filter(
    (fr) => fr.tipo === 'normal'
  );

  const guardarNuevo = (e) => {
    e.preventDefault();
    setError('');
    setCampos({});
    const cuerpo = {
      categoria: f.categoria,
      nombre: f.nombre.trim(),
      codigo: f.codigo.trim() || null,
      descripcion: f.descripcion.trim() || null,
      sin_servicio: f.sin_servicio,
      disponible_desde: f.disponible_desde,
      motivo: f.motivo.trim(),
    };
    if (f.sin_servicio) {
      // Nada vía oral: sin costo ni franjas.
    } else if (esAdicional) {
      cuerpo.cantidad_maxima = f.cantidad_maxima ? Number(f.cantidad_maxima) : null;
      cuerpo.costo = f.costoUnico;
    } else {
      cuerpo.franjas = franjasPacientes
        .filter((fr) => f.franjasCosto[fr.id])
        .map((fr) => ({ franja_id: fr.id, costo: f.franjasCosto[fr.id] }));
    }
    mutCrear.mutate(cuerpo, {
      onSuccess: () => navegar('/hoteleria/parametros'),
      onError: (err) => {
        setError(err?.message ?? 'No se pudo crear el ítem.');
        setCampos(err?.campos ?? {});
      },
    });
  };

  const guardarEdicion = (e) => {
    e.preventDefault();
    setError('');
    setCampos({});
    mutEditar.mutate(
      {
        nombre: f.nombre.trim(),
        codigo: f.codigo.trim() || null,
        descripcion: f.descripcion.trim() || null,
        cantidad_maxima: esAdicional && f.cantidad_maxima ? Number(f.cantidad_maxima) : null,
        motivo: f.motivo.trim(),
        version: itemActual.version,
      },
      {
        onSuccess: () => navegar('/hoteleria/parametros'),
        onError: (err) => {
          setError(err?.message ?? 'No se pudo guardar.');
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
      titulo={esNuevo ? 'Nueva dieta o menú' : 'Editar dieta o menú'}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <SalirSinGuardar hayCambios={Boolean(form)} />
      {!puedeEditar ? (
        <Aviso tipo="Atencion" titulo="No tienes permiso para editar parámetros." />
      ) : (
        <Seccion titulo="Dieta o menú">
          <form
            onSubmit={esNuevo ? guardarNuevo : guardarEdicion}
            className={estilos.formulario}
            noValidate
          >
            {error ? <Aviso tipo="Error" titulo={error} /> : null}
            <div className={estilos.rejilla}>
              <div>
                <label htmlFor="cat" className="texto-etiqueta">
                  Categoría
                </label>
                <select
                  id="cat"
                  value={f.categoria}
                  disabled={!esNuevo}
                  onChange={(e) => set('categoria', e.target.value)}
                >
                  {CATEGORIAS.map((c) => (
                    <option key={c.valor} value={c.valor}>
                      {c.texto}
                    </option>
                  ))}
                </select>
              </div>
              <CampoTexto
                etiqueta="Vigente desde"
                nombre="disponible_desde"
                fecha
                valor={f.disponible_desde}
                alCambiar={(v) => set('disponible_desde', v)}
                deshabilitado={!esNuevo}
              />
              <CampoTexto
                etiqueta="Nombre"
                nombre="nombre"
                valor={f.nombre}
                alCambiar={(v) => set('nombre', v)}
                mensajeError={campos.nombre}
              />
              <CampoTexto
                etiqueta="Código"
                nombre="codigo"
                valor={f.codigo}
                alCambiar={(v) => set('codigo', v)}
                opcional
                mensajeError={campos.codigo}
              />
            </div>
            <CampoTexto
              etiqueta="Descripción"
              nombre="descripcion"
              valor={f.descripcion}
              alCambiar={(v) => set('descripcion', v)}
              opcional
            />

            {esNuevo ? (
              <label>
                <input
                  type="checkbox"
                  checked={f.sin_servicio}
                  onChange={(e) => set('sin_servicio', e.target.checked)}
                />{' '}
                Nada vía oral (no se prepara, no se envía ni se cobra)
              </label>
            ) : null}

            {!f.sin_servicio && esAdicional ? (
              <div className={estilos.rejilla}>
                <CampoTexto
                  etiqueta="Costo"
                  nombre="costo"
                  valor={f.costoUnico}
                  alCambiar={(v) => set('costoUnico', v)}
                  placeholder="Ej. 3900.00000"
                  mensajeError={campos.costo}
                />
                <CampoTexto
                  etiqueta="Cantidad máxima por petición"
                  nombre="cantidad_maxima"
                  valor={f.cantidad_maxima}
                  alCambiar={(v) => set('cantidad_maxima', v)}
                  opcional
                />
              </div>
            ) : null}

            {!f.sin_servicio && !esAdicional && esNuevo ? (
              <Seccion titulo="Franjas en que se sirve y su costo">
                {franjasPacientes.map((fr) => (
                  <div key={fr.id} className={estilos.filaFranjaCosto}>
                    <label>
                      <input
                        type="checkbox"
                        checked={Boolean(f.franjasCosto[fr.id])}
                        onChange={(e) =>
                          set('franjasCosto', {
                            ...f.franjasCosto,
                            [fr.id]: e.target.checked ? (f.franjasCosto[fr.id] ?? '') : undefined,
                          })
                        }
                      />{' '}
                      {fr.nombre}
                    </label>
                    {f.franjasCosto[fr.id] !== undefined ? (
                      <CampoTexto
                        etiqueta="Costo"
                        nombre={`costo-${fr.id}`}
                        valor={f.franjasCosto[fr.id] ?? ''}
                        alCambiar={(v) => set('franjasCosto', { ...f.franjasCosto, [fr.id]: v })}
                      />
                    ) : (
                      <span />
                    )}
                    <span />
                  </div>
                ))}
              </Seccion>
            ) : null}

            <CampoTexto
              etiqueta="Motivo"
              nombre="motivo"
              valor={f.motivo}
              alCambiar={(v) => set('motivo', v)}
              placeholder="Ej. Otrosí n.º 3 del contrato"
              mensajeError={campos.motivo}
            />

            {esNuevo ? (
              <Aviso
                tipo="Info"
                titulo={`La dieta queda disponible desde el ${f.disponible_desde}`}
              >
                Nutrición clínica podrá asignarla en la programación de pacientes.
              </Aviso>
            ) : null}

            <div className={estilos.filaAcciones}>
              <Boton
                tipo="Secundario"
                texto="Cancelar"
                alHacerClic={() => navegar('/hoteleria/parametros')}
              />
              <Boton
                type="submit"
                tipo="Primario"
                texto={mutCrear.isPending || mutEditar.isPending ? 'Guardando…' : 'Guardar'}
                deshabilitado={mutCrear.isPending || mutEditar.isPending}
              />
            </div>
          </form>
        </Seccion>
      )}
    </Pantalla>
  );
}
