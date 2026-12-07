// Nuevo contrato (P2, T8) [API 6], [Figma · Nuevo contrato]. Permite copiar del
// contrato anterior (copiar_de) el catálogo, costos, franjas, horarios, reglas e
// impuestos.
import { useEffect, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla, SalirSinGuardar } from '../../components/layout/index.js';
import { Aviso, Boton, CampoTexto, Seccion, useNotificaciones } from '../../components/ui/index.js';
import { generarClaveIdempotencia, useContratos, useCrearContrato } from './api.js';
import estilos from './Parametros.module.css';

export function NuevoContratoPage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  const navegar = useNavigate();
  const { puede } = useSesion();
  const { notificar } = useNotificaciones();
  const puedeEditar = puede('parametros.editar');
  const contratos = useContratos();
  const mut = useCrearContrato();
  const claveRef = useRef(generarClaveIdempotencia());

  const [form, setForm] = useState({
    numero: '',
    contratista: '',
    nombre: '',
    vigente_desde: '',
    vigente_hasta: '',
    valor_total: '',
    copiar_de: '',
  });
  const set = (k, v) => setForm((p) => ({ ...p, [k]: v }));
  const [vigencias, setVigencias] = useState([{ anio: '', valor: '', motivo: '' }]);
  const [error, setError] = useState('');
  const [campos, setCampos] = useState({});
  const [tocado, setTocado] = useState(false);
  const [guardado, setGuardado] = useState(false);

  useEffect(() => {
    if (guardado) navegar('/hoteleria/parametros');
  }, [guardado, navegar]);

  const setVig = (i, k, v) =>
    setVigencias((prev) => prev.map((row, idx) => (idx === i ? { ...row, [k]: v } : row)));

  const guardar = (e) => {
    e.preventDefault();
    setError('');
    setCampos({});
    mut.mutate(
      {
        numero: form.numero.trim(),
        contratista: form.contratista.trim(),
        nombre: form.nombre.trim(),
        vigente_desde: form.vigente_desde,
        vigente_hasta: form.vigente_hasta,
        valor_total: form.valor_total || '0',
        copiar_de: form.copiar_de ? Number(form.copiar_de) : null,
        vigencias: vigencias
          .filter((v) => v.anio && v.valor)
          .map((v) => ({
            anio: Number(v.anio),
            valor: v.valor,
            motivo: v.motivo.trim() || 'Contrato nuevo',
          })),
        claveIdempotencia: claveRef.current,
      },
      {
        onSuccess: () => {
          claveRef.current = generarClaveIdempotencia();
          notificar({ mensaje: 'Contrato creado.' });
          setGuardado(true);
        },
        onError: (err) => {
          setError(err?.message ?? 'No se pudo crear el contrato.');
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
      titulo="Nuevo contrato"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <SalirSinGuardar hayCambios={tocado && !guardado} />
      {!puedeEditar ? (
        <Aviso tipo="Atencion" titulo="No tienes permiso para editar parámetros." />
      ) : (
        <Seccion titulo="Datos del contrato">
          <form
            onSubmit={guardar}
            className={estilos.formulario}
            onChange={() => setTocado(true)}
            noValidate
          >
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
                placeholder="Ej. 50220549420.00"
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

            <div>
              <label htmlFor="copiar-de" className="texto-etiqueta">
                Copiar parámetros de
              </label>
              <select
                id="copiar-de"
                value={form.copiar_de}
                onChange={(e) => set('copiar_de', e.target.value)}
              >
                <option value="">No copiar (contrato vacío)</option>
                {(contratos.data?.elementos ?? []).map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.nombre}
                  </option>
                ))}
              </select>
            </div>

            <Seccion titulo="Presupuesto por vigencia">
              {vigencias.map((v, i) => (
                <div key={i} className={estilos.rejilla}>
                  <CampoTexto
                    etiqueta="Año"
                    nombre={`anio-${i}`}
                    valor={v.anio}
                    alCambiar={(val) => setVig(i, 'anio', val)}
                  />
                  <CampoTexto
                    etiqueta="Valor"
                    nombre={`valor-${i}`}
                    valor={v.valor}
                    alCambiar={(val) => setVig(i, 'valor', val)}
                  />
                  <CampoTexto
                    etiqueta="Motivo"
                    nombre={`motivo-vig-${i}`}
                    valor={v.motivo}
                    alCambiar={(val) => setVig(i, 'motivo', val)}
                    placeholder="Contrato nuevo"
                    opcional
                  />
                  {vigencias.length > 1 ? (
                    <Boton
                      tipo="Secundario"
                      texto="Quitar"
                      alHacerClic={() =>
                        setVigencias((prev) => prev.filter((_, idx) => idx !== i))
                      }
                    />
                  ) : null}
                </div>
              ))}
              <Boton
                tipo="Secundario"
                texto="Agregar vigencia"
                alHacerClic={() =>
                  setVigencias((prev) => [...prev, { anio: '', valor: '', motivo: '' }])
                }
              />
            </Seccion>

            <div className={estilos.filaAcciones}>
              <Boton
                tipo="Secundario"
                texto="Cancelar"
                alHacerClic={() => navegar('/hoteleria/parametros')}
              />
              <Boton
                type="submit"
                tipo="Primario"
                texto={mut.isPending ? 'Guardando…' : 'Guardar'}
                deshabilitado={mut.isPending}
              />
            </div>
          </form>
        </Seccion>
      )}
    </Pantalla>
  );
}
