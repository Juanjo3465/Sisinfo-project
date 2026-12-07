// Pestaña «Dietas y menús» de Parámetros del contrato (P2, T7) [API 6].
import { useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import {
  AccionEnLinea,
  Aviso,
  CampoTexto,
  DialogoConfirmacion,
  Tabla,
  useEstadoDeConsulta,
  useNotificaciones,
} from '../../components/ui/index.js';
import { formatearFechaLarga, formatearPesos } from '../../formato.js';
import {
  generarClaveIdempotencia,
  useEditarMenuDieta,
  useFranjas,
  useHistorialCostos,
  useMenusDietas,
  useRegistrarCosto,
} from './api.js';
import estilos from './Parametros.module.css';

const ETIQUETA_CATEGORIA = {
  dieta: 'Dietas de pacientes',
  menu_medico: 'Menús de médicos',
  adicional: 'Productos de peticiones extra',
};
const ORDEN_CATEGORIA = ['dieta', 'menu_medico', 'adicional'];

function preciosTexto(item, nombresFranja = {}) {
  if (item.sin_servicio) return 'Sin precio';
  if (!item.costos || item.costos.length === 0) return '—';
  if (item.categoria === 'adicional') {
    const c = item.costos[0];
    return `Un solo precio: ${formatearPesos(c.valor)}`;
  }
  return item.costos
    .filter((c) => c.valor != null)
    .map((c) => {
      const nombre = nombresFranja[c.franja_id];
      return nombre ? `${nombre}: ${formatearPesos(c.valor)}` : formatearPesos(c.valor);
    })
    .join(' · ');
}

export function DietasMenusTab({ puedeEditar }) {
  const navegar = useNavigate();
  const [busqueda, setBusqueda] = useState('');
  const [categoria, setCategoria] = useState('');
  const [vigente, setVigente] = useState('');
  const franjasConsulta = useFranjas();
  const nombresFranja = Object.fromEntries(
    (franjasConsulta.data?.elementos ?? []).map((fr) => [fr.id, fr.nombre])
  );
  const consulta = useMenusDietas({
    q: busqueda || undefined,
    categoria: categoria || undefined,
    vigente: vigente === '' ? undefined : vigente === 'true',
  });
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos || d.elementos.length === 0,
    tituloVacio: 'Sin ítems en el catálogo',
  });

  const [itemCosto, setItemCosto] = useState(null); // ítem para el diálogo Cambiar costo
  const [itemEliminar, setItemEliminar] = useState(null);

  const elementos = consulta.data?.elementos ?? [];
  const porCategoria = ORDEN_CATEGORIA.map((cat) => ({
    cat,
    items: elementos.filter((i) => i.categoria === cat),
  })).filter((g) => g.items.length > 0);

  return (
    <>
      <div className={estilos.filtros}>
        <CampoTexto
          etiqueta="Buscar"
          nombre="buscar"
          valor={busqueda}
          alCambiar={setBusqueda}
          placeholder="Nombre o código"
        />
        <div>
          <label htmlFor="filtro-categoria" className="texto-etiqueta">
            Categoría
          </label>
          <select
            id="filtro-categoria"
            value={categoria}
            onChange={(e) => setCategoria(e.target.value)}
          >
            <option value="">Todas</option>
            <option value="dieta">Dietas de pacientes</option>
            <option value="menu_medico">Menús de médicos</option>
            <option value="adicional">Productos de peticiones extra</option>
          </select>
        </div>
        <div>
          <label htmlFor="filtro-vigente" className="texto-etiqueta">
            Vigencia
          </label>
          <select
            id="filtro-vigente"
            value={vigente}
            onChange={(e) => setVigente(e.target.value)}
          >
            <option value="">Todos</option>
            <option value="true">Vigentes</option>
            <option value="false">No vigentes</option>
          </select>
        </div>
      </div>

      {!estado.listo
        ? estado.elemento
        : porCategoria.map((grupo) => (
            <section key={grupo.cat}>
              <h3 className={`texto-titulo ${estilos.grupoCategoria}`}>
                {ETIQUETA_CATEGORIA[grupo.cat]} · {grupo.items.length}
              </h3>
              <Tabla
                columnas={[
                  {
                    clave: 'nombre',
                    titulo: 'Nombre',
                    render: (f) => (
                      <span>
                        {f.nombre}
                        {f.codigo ? ` (${f.codigo})` : ''}
                        {f.descripcion ? <small> · {f.descripcion}</small> : null}
                      </span>
                    ),
                  },
                  {
                    clave: 'precios',
                    titulo: 'Precio por tiempo de comida',
                    render: (f) => preciosTexto(f, nombresFranja),
                  },
                  {
                    clave: 'vigencia',
                    titulo: 'Vigencia',
                    render: (f) =>
                      `Desde el ${formatearFechaLarga(f.disponible_desde)}${
                        f.disponible_hasta
                          ? ` hasta el ${formatearFechaLarga(f.disponible_hasta)}`
                          : ''
                      }`,
                  },
                  puedeEditar
                    ? {
                        clave: 'acciones',
                        titulo: 'Acciones',
                        render: (f) => (
                          <span className={estilos.filaAcciones}>
                            <AccionEnLinea
                              texto="Editar"
                              alHacerClic={() => navegar(`/hoteleria/parametros/menu/${f.id}`)}
                            />
                            {!f.sin_servicio ? (
                              <AccionEnLinea
                                texto="Cambiar costo"
                                alHacerClic={() => setItemCosto(f)}
                              />
                            ) : null}
                            <AccionEnLinea
                              texto="Eliminar"
                              alHacerClic={() => setItemEliminar(f)}
                            />
                          </span>
                        ),
                      }
                    : null,
                ].filter(Boolean)}
                filas={grupo.items}
                mapearAMovil={(f) => ({
                  titulo: `${f.nombre}${f.codigo ? ` (${f.codigo})` : ''}`,
                  subtitulo: preciosTexto(f, nombresFranja),
                  accion: puedeEditar ? (
                    <span className={estilos.filaAcciones}>
                      <AccionEnLinea
                        texto="Editar"
                        alHacerClic={() => navegar(`/hoteleria/parametros/menu/${f.id}`)}
                      />
                      {!f.sin_servicio ? (
                        <AccionEnLinea
                          texto="Cambiar costo"
                          alHacerClic={() => setItemCosto(f)}
                        />
                      ) : null}
                      <AccionEnLinea
                        texto="Eliminar"
                        alHacerClic={() => setItemEliminar(f)}
                      />
                    </span>
                  ) : null,
                })}
              />
            </section>
          ))}

      {itemCosto ? (
        <DialogoCambiarCosto
          item={itemCosto}
          nombresFranja={nombresFranja}
          alCerrar={() => setItemCosto(null)}
        />
      ) : null}
      {itemEliminar ? (
        <DialogoEliminar item={itemEliminar} alCerrar={() => setItemEliminar(null)} />
      ) : null}
    </>
  );
}

function hoyBogota() {
  return new Intl.DateTimeFormat('fr-CA', { timeZone: 'America/Bogota' }).format(new Date());
}

function DialogoCambiarCosto({ item, nombresFranja, alCerrar }) {
  const { notificar } = useNotificaciones();
  const historial = useHistorialCostos(item.id);
  const mut = useRegistrarCosto(item.id);
  const claveRef = useRef(generarClaveIdempotencia());
  const esAdicional = item.categoria === 'adicional';
  const franjasItem = item.costos?.filter((c) => c.franja_id != null) ?? [];

  const [franjaId, setFranjaId] = useState(esAdicional ? '' : (franjasItem[0]?.franja_id ?? ''));
  const [valor, setValor] = useState('');
  const [vigenteDesde, setVigenteDesde] = useState(hoyBogota());
  const [motivo, setMotivo] = useState('');
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});

  const guardar = () => {
    setError('');
    setCampos({});
    if (!valor) {
      setCampos({ valor: 'Ingresa el costo.' });
      return;
    }
    if (motivo.trim().length < 1) {
      setCampos((c) => ({ ...c, motivo: 'El motivo es obligatorio.' }));
      return;
    }
    mut.mutate(
      {
        franja_id: esAdicional ? null : Number(franjaId),
        valor,
        vigente_desde: vigenteDesde,
        motivo: motivo.trim(),
        claveIdempotencia: claveRef.current,
      },
      {
        onSuccess: () => {
          claveRef.current = generarClaveIdempotencia();
          notificar({ mensaje: 'Costo actualizado.' });
          alCerrar();
        },
        onError: (err) => {
          setError(err?.message ?? 'No se pudo cambiar el costo.');
          setCampos(err?.campos ?? {});
        },
      }
    );
  };

  return (
    <DialogoConfirmacion
      abierto
      titulo={`Cambiar costo · ${item.nombre}`}
      textoConfirmar={mut.isPending ? 'Guardando…' : 'Guardar costo'}
      tipoConfirmar="Primario"
      alCancelar={alCerrar}
      alConfirmar={guardar}
    >
      <div className={estilos.formulario}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        {!esAdicional ? (
          <div>
            <label htmlFor="costo-franja" className="texto-etiqueta">
              Franja
            </label>
            <select
              id="costo-franja"
              value={franjaId}
              onChange={(e) => setFranjaId(e.target.value)}
            >
              {franjasItem.map((c) => (
                <option key={c.franja_id} value={c.franja_id}>
                  {nombresFranja[c.franja_id] ?? `Franja #${c.franja_id}`}
                </option>
              ))}
            </select>
          </div>
        ) : null}
        <CampoTexto
          etiqueta="Costo (hasta 5 decimales)"
          nombre="valor"
          valor={valor}
          alCambiar={setValor}
          placeholder="Ej. 21675.92000"
          mensajeError={campos.valor}
        />
        <CampoTexto
          etiqueta="Vigente desde"
          nombre="vigente_desde"
          fecha
          valor={vigenteDesde}
          alCambiar={setVigenteDesde}
          mensajeError={campos.vigente_desde}
        />
        <CampoTexto
          etiqueta="Motivo"
          nombre="motivo"
          valor={motivo}
          alCambiar={setMotivo}
          placeholder="Ej. Otrosí n.º 2"
          mensajeError={campos.motivo}
        />
        {historial.data?.elementos?.length ? (
          <div>
            <strong className="texto-etiqueta">Historial de costos</strong>
            <table className={estilos.tablaComparativa}>
              <thead>
                <tr>
                  {!esAdicional ? <th>Franja</th> : null}
                  <th>Valor</th>
                  <th>Vigencia</th>
                  <th>Motivo</th>
                </tr>
              </thead>
              <tbody>
                {historial.data.elementos.map((h) => (
                  <tr key={h.id}>
                    {!esAdicional ? (
                      <td>{nombresFranja[h.franja_id] ?? `Franja #${h.franja_id}`}</td>
                    ) : null}
                    <td>{formatearPesos(h.valor)}</td>
                    <td>
                      {formatearFechaLarga(h.vigente_desde)}
                      {h.vigente_hasta ? ` – ${formatearFechaLarga(h.vigente_hasta)}` : ' (Vigente)'}
                    </td>
                    <td>{h.motivo}</td>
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

function DialogoEliminar({ item, alCerrar }) {
  const { notificar } = useNotificaciones();
  const mut = useEditarMenuDieta(item.id);
  const [fecha, setFecha] = useState(hoyBogota());
  const [motivo, setMotivo] = useState('');
  const [error, setError] = useState('');

  const confirmar = () => {
    setError('');
    if (motivo.trim().length < 1) {
      setError('El motivo es obligatorio.');
      return;
    }
    mut.mutate(
      { disponible_hasta: fecha, motivo: motivo.trim(), version: item.version },
      {
        onSuccess: () => {
          notificar({ mensaje: 'Ítem dado de baja desde la fecha indicada.' });
          alCerrar();
        },
        onError: (err) => setError(err?.message ?? 'No se pudo eliminar el ítem.'),
      }
    );
  };

  return (
    <DialogoConfirmacion
      abierto
      titulo={`Eliminar · ${item.nombre}`}
      mensaje="El ítem deja de ofrecerse desde la fecha indicada. Lo ya servido se sigue liquidando con su costo."
      textoConfirmar={mut.isPending ? 'Guardando…' : 'Dejar de ofrecer'}
      tipoConfirmar="Alerta"
      alCancelar={alCerrar}
      alConfirmar={confirmar}
    >
      <div className={estilos.formulario}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        <CampoTexto
          etiqueta="Disponible hasta"
          nombre="disponible_hasta"
          fecha
          valor={fecha}
          alCambiar={setFecha}
        />
        <CampoTexto etiqueta="Motivo" nombre="motivo" valor={motivo} alCambiar={setMotivo} />
      </div>
    </DialogoConfirmacion>
  );
}
