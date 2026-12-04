// Pestañas «Impuestos» y «Contrato» de Parámetros del contrato (P2, T8) [API 6].
import { useState } from 'react';
import {
  Aviso,
  Boton,
  CampoTexto,
  DialogoConfirmacion,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { formatearPesos } from '../../formato.js';
import { useContratos, useImpuestos, useRegistrarImpuesto } from './api.js';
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
              render: (f) => `Desde el ${f.vigente_desde}`,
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
  const mut = useRegistrarImpuesto();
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
    mut.mutate(form, {
      onSuccess: alCerrar,
      onError: (err) => {
        setError(err?.message ?? 'No se pudo registrar el impuesto.');
        setCampos(err?.campos ?? {});
      },
    });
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
                render: (f) => `${f.vigente_desde} al ${f.vigente_hasta}`,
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
          <Boton tipo="Primario" texto="Nuevo contrato" alHacerClic={alNuevoContrato} />
        </div>
      ) : null}
    </>
  );
}
