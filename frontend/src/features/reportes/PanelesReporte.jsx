import {
  Aviso,
  GraficaBarras,
  Seccion,
  Tabla,
  TarjetaIndicador,
} from '../../components/ui/index.js';
import { formatearFechaCorta } from '../../formato.js';
import {
  etiquetaArea,
  etiquetaConcepto,
  etiquetaEntrega,
  etiquetaFuente,
  SIN_DATOS,
  textoCantidad,
  textoDecimal,
  textoLegible,
  textoMonto,
  textoPorcentaje,
  valorBarra,
} from './formatoReportes.js';
import { nombreFranja, suma } from './reglasReporte.js';
import estilos from './Reportes.module.css';

const conId = (filas = [], clave) => filas.map((f, i) => ({ ...f, id: clave ? clave(f, i) : i }));
const pares = (mapa = {}) =>
  Object.entries(mapa ?? {}).map(([codigo, cantidad]) => ({ id: codigo, codigo, cantidad }));

/** Aviso de módulos cuya lectura aún no está conectada (sus secciones salen en `null`). */
export function AvisoFuentesPendientes({ fuentes = [] }) {
  if (!fuentes.length) return null;
  return (
    <Aviso
      tipo="Atencion"
      titulo="Reporte parcial"
      detalle={`Aún no hay datos de: ${fuentes.map(etiquetaFuente).join(', ')}. Esas secciones se muestran como «${SIN_DATOS}».`}
    />
  );
}

function SinDatos() {
  return <p className="texto-secundario">Sin datos para este periodo.</p>;
}

function Bloque({ titulo, datos, children }) {
  return (
    <Seccion titulo={titulo} className={estilos.bloque}>
      {datos === null || datos === undefined ? (
        <p className="texto-secundario">{`Fuente pendiente · ${SIN_DATOS}`}</p>
      ) : (
        children
      )}
    </Seccion>
  );
}

function TablaConteo({ datos, etiqueta, titulo }) {
  const filas = pares(datos);
  if (!filas.length) return <SinDatos />;
  return (
    <Tabla
      columnas={[
        { clave: 'codigo', titulo, render: (f) => etiqueta(f.codigo) },
        { clave: 'cantidad', titulo: 'Cantidad', render: (f) => textoCantidad(f.cantidad) },
      ]}
      filas={filas}
      mapearAMovil={(f) => ({ titulo: etiqueta(f.codigo), valor: textoCantidad(f.cantidad) })}
    />
  );
}

// --- Desempeño ----------------------------------------------------------------------------

export function PanelDesempeno({ datos }) {
  const op = datos.oportunidad_peticiones;
  const medicos = datos.comidas_medicos;
  const envios = conId(datos.envios ?? [], (e) => `${e.servicio_id}-${e.franja_id}`);
  return (
    <div className={estilos.panel}>
      <div className={estilos.indicadores}>
        <TarjetaIndicador
          titulo="Peticiones extra a tiempo"
          valor={op ? textoPorcentaje(op.porcentaje) : SIN_DATOS}
          detalle={
            op
              ? `${textoCantidad(op.a_tiempo)} de ${textoCantidad(op.registradas)} dentro de ${op.plazo_min} min`
              : undefined
          }
        />
        <TarjetaIndicador
          titulo="Entregas fallidas"
          valor={datos.entregas_fallidas ? textoCantidad(suma(datos.entregas_fallidas)) : SIN_DATOS}
          detalle={
            datos.entregas_fallidas
              ? Object.entries(datos.entregas_fallidas)
                  .map(([k, n]) => `${etiquetaEntrega(k)}: ${textoCantidad(n)}`)
                  .join(' · ')
              : undefined
          }
        />
        <TarjetaIndicador
          titulo="Comidas de médicos en convenio"
          valor={medicos ? textoCantidad(medicos.dentro_convenio) : SIN_DATOS}
          detalle={
            medicos
              ? `Fuera del convenio: ${textoCantidad(medicos.fuera_convenio)} · Sin marcación: ${textoCantidad(medicos.sin_marcacion)}`
              : undefined
          }
        />
      </div>

      <Bloque titulo="Cumplimiento de envíos por servicio y franja" datos={datos.envios}>
        {envios.length ? (
          <>
            <GraficaBarras
              maximo={100}
              elementos={envios.map((e) => ({
                etiqueta: `${e.servicio} · ${e.franja}`,
                valor: valorBarra(e.porcentaje_cumplimiento),
                valorTexto: textoPorcentaje(e.porcentaje_cumplimiento),
              }))}
            />
            <Tabla
              columnas={[
                { clave: 'servicio', titulo: 'Servicio' },
                { clave: 'franja', titulo: 'Franja' },
                { clave: 'a_tiempo', titulo: 'A tiempo', render: (e) => textoCantidad(e.a_tiempo) },
                { clave: 'tarde', titulo: 'Tarde', render: (e) => textoCantidad(e.tarde) },
                {
                  clave: 'sin_confirmar',
                  titulo: 'Sin confirmar',
                  render: (e) => textoCantidad(e.sin_confirmar),
                },
                {
                  clave: 'porcentaje_cumplimiento',
                  titulo: 'Cumplimiento',
                  render: (e) => textoPorcentaje(e.porcentaje_cumplimiento),
                },
                {
                  clave: 'tardanza_promedio_min',
                  titulo: 'Tardanza promedio',
                  render: (e) =>
                    e.tardanza_promedio_min === null
                      ? SIN_DATOS
                      : `${textoCantidad(e.tardanza_promedio_min)} min`,
                },
              ]}
              filas={envios}
              mapearAMovil={(e) => ({
                titulo: `${e.servicio} · ${e.franja}`,
                detalle: `A tiempo ${textoCantidad(e.a_tiempo)} · Tarde ${textoCantidad(e.tarde)}`,
                valor: textoPorcentaje(e.porcentaje_cumplimiento),
              })}
            />
          </>
        ) : (
          <SinDatos />
        )}
      </Bloque>

      <Bloque titulo="Dietas por especialidad" datos={datos.dietas_por_especialidad}>
        {datos.dietas_por_especialidad?.length ? (
          <GraficaBarras
            elementos={datos.dietas_por_especialidad.map((c) => ({
              etiqueta: c.especialidad,
              valor: c.cantidad,
              valorTexto: textoCantidad(c.cantidad),
            }))}
          />
        ) : (
          <SinDatos />
        )}
      </Bloque>

      <Bloque
        titulo="Peticiones extra por servicio y producto"
        datos={datos.peticiones_por_servicio_y_producto}
      >
        {datos.peticiones_por_servicio_y_producto?.length ? (
          <Tabla
            columnas={[
              { clave: 'servicio', titulo: 'Servicio' },
              { clave: 'producto', titulo: 'Producto' },
              { clave: 'cantidad', titulo: 'Cantidad', render: (f) => textoCantidad(f.cantidad) },
            ]}
            filas={conId(
              datos.peticiones_por_servicio_y_producto,
              (f) => `${f.servicio_id}-${f.menu_dieta_id}`
            )}
            mapearAMovil={(f) => ({
              titulo: f.producto,
              detalle: f.servicio,
              valor: textoCantidad(f.cantidad),
            })}
          />
        ) : (
          <SinDatos />
        )}
      </Bloque>

      <div className={estilos.dosColumnas}>
        <Bloque titulo="Novedades por tipo" datos={datos.novedades_por_tipo}>
          <TablaConteo datos={datos.novedades_por_tipo} etiqueta={textoLegible} titulo="Tipo" />
        </Bloque>
        <Bloque titulo="Contingencias" datos={datos.contingencias_por_tipo}>
          <TablaConteo datos={datos.contingencias_por_tipo} etiqueta={textoLegible} titulo="Tipo" />
        </Bloque>
      </div>
    </div>
  );
}

// --- Consumo ------------------------------------------------------------------------------

export function PanelConsumo({ datos, franjas }) {
  const proyeccion = datos.proyeccion_mes;
  const porServicio = conId(datos.por_servicio ?? []);
  return (
    <div className={estilos.panel}>
      <div className={estilos.indicadores}>
        <TarjetaIndicador
          titulo="Consumo a la fecha"
          valor={proyeccion ? textoMonto(proyeccion.total_a_la_fecha) : SIN_DATOS}
          detalle={
            proyeccion
              ? `${textoCantidad(proyeccion.dias_transcurridos)} de ${textoCantidad(proyeccion.dias_del_mes)} días`
              : undefined
          }
        />
        <TarjetaIndicador
          titulo="Promedio por día"
          valor={proyeccion ? textoMonto(proyeccion.promedio_por_dia) : SIN_DATOS}
        />
        <TarjetaIndicador
          titulo="Proyección del mes"
          valor={proyeccion ? textoMonto(proyeccion.proyeccion_mes) : SIN_DATOS}
          detalle="Si se mantiene el ritmo actual"
        />
      </div>

      <Bloque titulo="Totales diarios" datos={datos.totales_diarios}>
        {datos.totales_diarios?.length ? (
          <Tabla
            columnas={[
              { clave: 'fecha', titulo: 'Fecha', render: (f) => formatearFechaCorta(f.fecha) },
              {
                clave: 'por_franja',
                titulo: 'Por tiempo de comida',
                render: (f) =>
                  f.por_franja
                    .map(
                      (p) => `${nombreFranja(franjas, p.franja_id)}: ${textoCantidad(p.cantidad)}`
                    )
                    .join(' · '),
              },
              { clave: 'valor', titulo: 'Valor', render: (f) => textoMonto(f.valor) },
            ]}
            filas={conId(datos.totales_diarios, (f) => f.fecha)}
            mapearAMovil={(f) => ({
              titulo: formatearFechaCorta(f.fecha),
              valor: textoMonto(f.valor),
            })}
          />
        ) : (
          <SinDatos />
        )}
      </Bloque>

      <Bloque
        titulo="Promedio diario por tiempo de comida"
        datos={datos.promedio_diario_por_franja}
      >
        {datos.promedio_diario_por_franja?.length ? (
          <Tabla
            columnas={[
              {
                clave: 'franja',
                titulo: 'Tiempo de comida',
                render: (f) => nombreFranja(franjas, f.franja_id),
              },
              {
                clave: 'cantidad_promedio',
                titulo: 'Raciones por día',
                render: (f) => textoDecimal(f.cantidad_promedio),
              },
              {
                clave: 'valor_promedio',
                titulo: 'Valor por día',
                render: (f) => textoMonto(f.valor_promedio),
              },
            ]}
            filas={conId(datos.promedio_diario_por_franja, (f) => String(f.franja_id))}
            mapearAMovil={(f) => ({
              titulo: nombreFranja(franjas, f.franja_id),
              detalle: `${textoDecimal(f.cantidad_promedio)} raciones`,
              valor: textoMonto(f.valor_promedio),
            })}
          />
        ) : (
          <SinDatos />
        )}
      </Bloque>

      <Bloque titulo="Consumo por piso" datos={datos.por_servicio}>
        {porServicio.length ? (
          <GraficaBarras
            elementos={porServicio.map((s) => ({
              etiqueta: s.servicio ?? 'Sin piso',
              valor: s.cantidad,
              valorTexto: `${textoCantidad(s.cantidad)} · ${textoMonto(s.valor)}`,
            }))}
          />
        ) : (
          <SinDatos />
        )}
      </Bloque>

      <div className={estilos.dosColumnas}>
        <Bloque titulo="Consumo por área" datos={datos.por_area}>
          {datos.por_area?.length ? (
            <Tabla
              columnas={[
                { clave: 'area', titulo: 'Área', render: (f) => etiquetaArea(f.area) },
                { clave: 'cantidad', titulo: 'Raciones', render: (f) => textoCantidad(f.cantidad) },
                { clave: 'valor', titulo: 'Valor', render: (f) => textoMonto(f.valor) },
              ]}
              filas={conId(datos.por_area, (f) => f.area)}
              mapearAMovil={(f) => ({ titulo: etiquetaArea(f.area), valor: textoMonto(f.valor) })}
            />
          ) : (
            <SinDatos />
          )}
        </Bloque>
        <Bloque titulo="Residentes e internos" datos={datos.residentes_internos}>
          {datos.residentes_internos?.length ? (
            <Tabla
              columnas={[
                { clave: 'fecha', titulo: 'Fecha', render: (f) => formatearFechaCorta(f.fecha) },
                {
                  clave: 'concepto',
                  titulo: 'Concepto',
                  render: (f) => etiquetaConcepto(f.concepto),
                },
                { clave: 'cantidad', titulo: 'Raciones', render: (f) => textoCantidad(f.cantidad) },
                { clave: 'valor', titulo: 'Valor', render: (f) => textoMonto(f.valor) },
              ]}
              filas={conId(datos.residentes_internos)}
              mapearAMovil={(f) => ({
                titulo: `${formatearFechaCorta(f.fecha)} · ${etiquetaConcepto(f.concepto)}`,
                valor: textoMonto(f.valor),
              })}
            />
          ) : (
            <SinDatos />
          )}
        </Bloque>
      </div>

      <Bloque titulo="Costo de la ración por paciente día" datos={datos.racion_paciente_dia}>
        {datos.racion_paciente_dia?.length ? (
          <Tabla
            columnas={[
              { clave: 'fecha', titulo: 'Fecha', render: (f) => formatearFechaCorta(f.fecha) },
              { clave: 'valor', titulo: 'Valor del día', render: (f) => textoMonto(f.valor) },
              {
                clave: 'camas_ocupadas',
                titulo: 'Camas ocupadas',
                render: (f) => textoCantidad(f.camas_ocupadas),
              },
              {
                clave: 'costo',
                titulo: 'Costo por paciente',
                render: (f) =>
                  f.costo === null ? `${SIN_DATOS} (sin camas)` : textoMonto(f.costo),
              },
            ]}
            filas={conId(datos.racion_paciente_dia, (f) => f.fecha)}
            mapearAMovil={(f) => ({
              titulo: formatearFechaCorta(f.fecha),
              detalle: `${textoCantidad(f.camas_ocupadas)} camas`,
              valor: f.costo === null ? `${SIN_DATOS} (sin camas)` : textoMonto(f.costo),
            })}
          />
        ) : (
          <SinDatos />
        )}
      </Bloque>
    </div>
  );
}

// --- Presupuesto --------------------------------------------------------------------------

export function PanelPresupuesto({ datos }) {
  const vigencias = conId(datos.vigencias ?? [], (v) => String(v.anio));
  return (
    <div className={estilos.panel}>
      <div className={estilos.indicadores}>
        <TarjetaIndicador
          titulo="Valor del contrato"
          valor={datos.contrato ? textoMonto(datos.contrato.valor_total) : SIN_DATOS}
        />
      </div>
      <Bloque titulo="Ejecución por vigencia" datos={datos.vigencias}>
        {vigencias.length ? (
          <>
            <GraficaBarras
              maximo={100}
              elementos={vigencias.map((v) => ({
                etiqueta: `Vigencia ${v.anio}`,
                valor: valorBarra(v.porcentaje_ejecutado),
                valorTexto: textoPorcentaje(v.porcentaje_ejecutado),
              }))}
            />
            <Tabla
              columnas={[
                { clave: 'anio', titulo: 'Vigencia' },
                { clave: 'valor', titulo: 'Valor', render: (v) => textoMonto(v.valor) },
                { clave: 'ejecutado', titulo: 'Ejecutado', render: (v) => textoMonto(v.ejecutado) },
                { clave: 'saldo', titulo: 'Saldo', render: (v) => textoMonto(v.saldo) },
                {
                  clave: 'porcentaje_ejecutado',
                  titulo: 'Ejecución',
                  render: (v) => textoPorcentaje(v.porcentaje_ejecutado),
                },
              ]}
              filas={vigencias}
              mapearAMovil={(v) => ({
                titulo: `Vigencia ${v.anio}`,
                detalle: `Saldo ${textoMonto(v.saldo)}`,
                valor: textoPorcentaje(v.porcentaje_ejecutado),
              })}
            />
          </>
        ) : (
          <SinDatos />
        )}
      </Bloque>
    </div>
  );
}
