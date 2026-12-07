// Pestañas «Impuestos» y «Contrato» de Parámetros del contrato (P2, T8) [API 6].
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
import { formatearFechaLarga, formatearPesos } from '../../formato.js';
import {
  generarClaveIdempotencia,
  useContratos,
  useEditarContrato,
  useImpuestos,
  useRegistrarImpuesto,
} from './api.js';
import estilos from './Parametros.module.css';

const CONCEPTO_ETIQUETA = {
  menu_medico: 'Menús de médicos residentes e internos',
  dieta: 'Dietas de pacientes',
  adicional: 'Productos de peticiones extra',
};

function hoyBogota() {
  return new Intl.DateTimeFormat('fr-CA', { timeZone: 'America/Bogota' }).format(new Date());
}

export function ImpuestosTab({ puedeEditar }) {
  const consulta = useImpuestos();
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos || d.elementos.length === 0,
    tituloVacio: 'Sin impuestos configurados',
  });
  const [nuevo, setNuevo] = useState(false);

  return (
    <>
      <h3 className={`texto-titulo ${estilos.grupoCategoria}`}>Impuestos por concepto</h3>
      {!estado.listo ? (
        estado.elemento
      ) : (
        <Tabla
          columnas={[
            {
              clave: 'concepto',
              titulo: 'Concepto',
              render: (f) => CONCEPTO_ETIQUETA[f.concepto] ?? f.concepto,
            },
            { clave: 'nombre', titulo: 'Impuesto' },
            { clave: 'porcentaje', titulo: 'Porcentaje', render: (f) => `${f.porcentaje} %` },
            {
              clave: 'vigencia',
              titulo: 'Vigencia',
              render: (f) =>
                `Desde el ${formatearFechaLarga(f.vigente_desde)}${
                  f.vigente_hasta ? ` hasta el ${formatearFechaLarga(f.vigente_hasta)}` : ''
                }`,
            },
            { clave: 'motivo', titulo: 'Motivo' },
          ]}
          filas={consulta.data.elementos.map((e) => ({ ...e, id: e.id }))}
          mapearAMovil={(f) => ({
            titulo: CONCEPTO_ETIQUETA[f.concepto] ?? f.concepto,
            subtitulo: `${f.nombre} · ${f.porcentaje} %`,
          })}
        />
      )}
      {puedeEditar ? (
        <div className={estilos.filaAcciones}>
          <Boton tipo="Primario" texto="Nuevo impuesto" alHacerClic={() => setNuevo(true)} />
        </div>
      ) : null}
      {nuevo ? <DialogoNuevoImpuesto alCerrar={() => setNuevo(false)} /> : null}
    </>
  );
}

function DialogoNuevoImpuesto({ alCerrar }) {
  const { notificar } = useNotificaciones();
  const mut = useRegistrarImpuesto();
  const claveRef = useRef(generarClaveIdempotencia());
  const [form, setForm] = useState({
    concepto: 'menu_medico',
    nombre: 'Impuesto al consumo',
    porcentaje: '',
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
          notificar({ mensaje: 'Impuesto registrado.' });
          alCerrar();
        },
        onError: (err) => {
          setError(err?.message ?? 'No se pudo registrar el impuesto.');
          setCampos(err?.campos ?? {});
        },
      }
    );
  };

  return (
    <DialogoConfirmacion
      abierto
      titulo="Nuevo impuesto"
      textoConfirmar={mut.isPending ? 'Guardando…' : 'Guardar'}
      alCancelar={alCerrar}
      alConfirmar={guardar}
    >
      <div className={estilos.formulario}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        <div>
          <label htmlFor="imp-concepto" className="texto-etiqueta">
            Concepto
          </label>
          <select
            id="imp-concepto"
            value={form.concepto}
            onChange={(e) => set('concepto', e.target.value)}
          >
            <option value="menu_medico">Menús de médicos</option>
            <option value="dieta">Dietas de pacientes</option>
            <option value="adicional">Productos de peticiones extra</option>
          </select>
        </div>
        <CampoTexto
          etiqueta="Nombre del impuesto"
          nombre="nombre"
          valor={form.nombre}
          alCambiar={(v) => set('nombre', v)}
          mensajeError={campos.nombre}
        />
        <CampoTexto
          etiqueta="Porcentaje"
          nombre="porcentaje"
          valor={form.porcentaje}
          alCambiar={(v) => set('porcentaje', v)}
          placeholder="Ej. 8.00"
          mensajeError={campos.porcentaje}
        />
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

export function ContratoTab({ puedeEditar, alNuevoContrato }) {
  const consulta = useContratos();
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos || d.elementos.length === 0,
    tituloVacio: 'Sin contratos registrados',
  });
  const [editarContrato, setEditarContrato] = useState(null);

  const contratos = consulta.data?.elementos ?? [];
  const vigente = contratos.find((c) => c.estado === 'vigente') ?? contratos[contratos.length - 1];

  return (
    <>
      <h3 className={`texto-titulo ${estilos.grupoCategoria}`}>Contratos</h3>
      {!estado.listo ? (
        estado.elemento
      ) : (
        <>
          <Tabla
            columnas={[
              { clave: 'nombre', titulo: 'Contrato' },
              { clave: 'contratista', titulo: 'Contratista' },
              {
                clave: 'vigencia',
                titulo: 'Vigencia',
                render: (f) =>
                  `${formatearFechaLarga(f.vigente_desde)} al ${formatearFechaLarga(f.vigente_hasta)}`,
              },
              {
                clave: 'valor_total',
                titulo: 'Valor total',
                render: (f) => formatearPesos(f.valor_total),
              },
              {
                clave: 'estado',
                titulo: 'Estado',
                render: (f) =>
                  f.estado === 'vigente'
                    ? 'Vigente'
                    : f.estado === 'siguiente'
                      ? 'Siguiente'
                      : 'Terminado',
              },
            ]}
            filas={contratos.map((c) => ({ ...c }))}
            mapearAMovil={(f) => ({
              titulo: f.nombre,
              subtitulo: `${f.contratista} · ${f.estado}`,
            })}
          />

          {vigente ? (
            <>
              <h3 className={`texto-titulo ${estilos.grupoCategoria}`}>
                Presupuesto por vigencia · {vigente.nombre}
              </h3>
              <Tabla
                columnas={[
                  { clave: 'anio', titulo: 'Año' },
                  { clave: 'valor', titulo: 'Valor', render: (f) => formatearPesos(f.valor) },
                  { clave: 'motivo', titulo: 'Motivo' },
                ]}
                filas={(vigente.vigencias ?? []).map((v) => ({ ...v, id: v.anio }))}
                mapearAMovil={(f) => ({
                  titulo: String(f.anio),
                  subtitulo: formatearPesos(f.valor),
                })}
              />
            </>
          ) : null}
        </>
      )}

      {puedeEditar ? (
        <div className={estilos.filaAcciones}>
          {vigente ? (
            <Boton
              tipo="Secundario"
              texto="Editar contrato"
              alHacerClic={() => setEditarContrato(vigente)}
            />
          ) : null}
          <Boton tipo="Primario" texto="Nuevo contrato" alHacerClic={alNuevoContrato} />
        </div>
      ) : null}

      {editarContrato ? (
        <DialogoEditarContrato
          contrato={editarContrato}
          alCerrar={() => setEditarContrato(null)}
        />
      ) : null}
    </>
  );
}

function DialogoEditarContrato({ contrato, alCerrar }) {
  const { notificar } = useNotificaciones();
  const mut = useEditarContrato();
  const [form, setForm] = useState({
    numero: contrato.numero ?? '',
    contratista: contrato.contratista ?? '',
    nombre: contrato.nombre ?? '',
    vigente_desde: contrato.vigente_desde ?? '',
    vigente_hasta: contrato.vigente_hasta ?? '',
    valor_total: contrato.valor_total ?? '',
    motivo: '',
  });
  const [vigencias, setVigencias] = useState(
    (contrato.vigencias ?? []).map((v) => ({
      anio: String(v.anio),
      valor: String(v.valor),
      motivo: v.motivo ?? '',
    }))
  );
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});
  const set = (k, v) => setForm((p) => ({ ...p, [k]: v }));
  const setVig = (i, k, v) =>
    setVigencias((prev) => prev.map((row, idx) => (idx === i ? { ...row, [k]: v } : row)));

  const guardar = () => {
    setError('');
    setCampos({});
    mut.mutate(
      {
        numero: form.numero.trim(),
        contratista: form.contratista.trim(),
        nombre: form.nombre.trim(),
        vigente_desde: form.vigente_desde,
        vigente_hasta: form.vigente_hasta,
        valor_total: form.valor_total,
        vigencias: vigencias
          .filter((v) => v.anio && v.valor)
          .map((v) => ({
            anio: Number(v.anio),
            valor: v.valor,
            motivo: v.motivo.trim() || form.motivo.trim() || 'Ajuste',
          })),
        motivo: form.motivo.trim(),
        version: contrato.version,
      },
      {
        onSuccess: () => {
          notificar({ mensaje: 'Contrato actualizado.' });
          alCerrar();
        },
        onError: (err) => {
          setError(err?.message ?? 'No se pudo actualizar el contrato.');
          setCampos(err?.campos ?? {});
        },
      }
    );
  };

  return (
    <DialogoConfirmacion
      abierto
      titulo={`Editar contrato · ${contrato.nombre}`}
      textoConfirmar={mut.isPending ? 'Guardando…' : 'Guardar cambios'}
      alCancelar={alCerrar}
      alConfirmar={guardar}
    >
      <div className={estilos.formulario}>
        {error ? <Aviso tipo="Error" titulo={error} /> : null}
        <div className={estilos.rejilla}>
          <CampoTexto
            etiqueta="Número"
            nombre="numero"
            valor={form.numero}
            alCambiar={(v) => set('numero', v)}
            mensajeError={campos.numero}
          />
          <CampoTexto
            etiqueta="Contratista"
            nombre="contratista"
            valor={form.contratista}
            alCambiar={(v) => set('contratista', v)}
            mensajeError={campos.contratista}
          />
          <CampoTexto
            etiqueta="Nombre"
            nombre="nombre"
            valor={form.nombre}
            alCambiar={(v) => set('nombre', v)}
            mensajeError={campos.nombre}
          />
          <CampoTexto
            etiqueta="Valor total"
            nombre="valor_total"
            valor={form.valor_total}
            alCambiar={(v) => set('valor_total', v)}
            mensajeError={campos.valor_total}
          />
          <CampoTexto
            etiqueta="Vigente desde"
            nombre="vigente_desde"
            fecha
            valor={form.vigente_desde}
            alCambiar={(v) => set('vigente_desde', v)}
            mensajeError={campos.vigente_desde}
          />
          <CampoTexto
            etiqueta="Vigente hasta"
            nombre="vigente_hasta"
            fecha
            valor={form.vigente_hasta}
            alCambiar={(v) => set('vigente_hasta', v)}
            mensajeError={campos.vigente_hasta}
          />
        </div>
        {vigencias.map((v, i) => (
          <div key={i} className={estilos.rejilla}>
            <CampoTexto
              etiqueta="Año"
              nombre={`edit-anio-${i}`}
              valor={v.anio}
              alCambiar={(val) => setVig(i, 'anio', val)}
            />
            <CampoTexto
              etiqueta="Valor"
              nombre={`edit-valor-${i}`}
              valor={v.valor}
              alCambiar={(val) => setVig(i, 'valor', val)}
            />
            <CampoTexto
              etiqueta="Motivo vigencia"
              nombre={`edit-motivo-${i}`}
              valor={v.motivo}
              alCambiar={(val) => setVig(i, 'motivo', val)}
              opcional
            />
            <Boton
              tipo="Secundario"
              texto="Quitar"
              alHacerClic={() => setVigencias((prev) => prev.filter((_, idx) => idx !== i))}
            />
          </div>
        ))}
        <Boton
          tipo="Secundario"
          texto="Agregar vigencia"
          alHacerClic={() =>
            setVigencias((prev) => [...prev, { anio: '', valor: '', motivo: '' }])
          }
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
