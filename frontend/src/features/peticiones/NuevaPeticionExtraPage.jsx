import { useEffect, useMemo, useRef, useState } from 'react';
import { useLocation, useNavigate } from 'react-router';
import { erroresDeCampo, useAccionConConfirmacion } from '../../api/ayudas.js';
import { ErrorApi } from '../../api/cliente.js';
import { Pantalla, SalirSinGuardar } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  DialogoConfirmacion,
  OpcionLista,
  Seccion,
  Selector,
  useNotificaciones,
} from '../../components/ui/index.js';
import { Campana } from '../inicio/index.js';
import { useFranjas, useMenusDietas } from '../parametros/index.js';
import { hoyBogota, usePacientesBusqueda, useRegistrarPeticion } from './api.js';
import {
  franjaQueContiene,
  horaBogota,
  instanteBogota,
  motivoSinAhoraParaDieta,
} from './entrega.js';
import estilos from './Peticiones.module.css';

// Dieta: el backend ya reemplaza la lista de P3 real; el formulario y el diálogo siguen el
// contrato unificado de `efectos` (§7.6), igual en los manejadores MSW (`simulacion.js`).
function textoPaciente(p) {
  const ubicacion = [p.cama ? `Cama ${p.cama}` : null, p.seccion?.nombre].filter(Boolean);
  return [p.nombre ?? `Paciente #${p.id}`, ...ubicacion].join(' · ');
}

function ListaEfectos({ titulo, elementos, texto }) {
  if (!elementos?.length) return null;
  return (
    <>
      <p className="texto-cuerpo-fuerte">{titulo}</p>
      <ul className={estilos.listaEfectos}>
        {elementos.map((e) => (
          <li key={e.id} className="texto-cuerpo">
            {texto(e)}
          </li>
        ))}
      </ul>
    </>
  );
}

/**
 * Nueva petición extra (Enfermería y Nutrición) — ficha `nueva-peticion-extra.md`.
 * Cabecera: horario Visible; regreso por migas y «Cancelar».
 */
export function NuevaPeticionExtraPage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;
  const base = (rutaActual ?? `/${rolBase}/peticiones/nueva`).replace(/\/nueva$/, '');
  const navegar = useNavigate();
  const { state } = useLocation();
  const { notificar } = useNotificaciones();
  const hoy = hoyBogota();
  const ahora = horaBogota();

  // Desde DetalleDieta (P3) el paciente llega en el estado de navegación, nunca en la URL.
  const [paciente, setPaciente] = useState(state?.paciente ?? null);
  const [busqueda, setBusqueda] = useState('');
  const [menuId, setMenuId] = useState('');
  const [cantidad, setCantidad] = useState('1');
  const [entregaTipo, setEntregaTipo] = useState('');
  const [franjaId, setFranjaId] = useState('');
  const [hora, setHora] = useState('');
  const [justificacion, setJustificacion] = useState('');
  const [errores, setErrores] = useState({});
  const [resumen, setResumen] = useState(null);
  const [creada, setCreada] = useState(null);

  const refPaciente = useRef(null);
  const refProducto = useRef(null);
  const refCantidad = useRef(null);
  const refEntrega = useRef(null);
  const refFranja = useRef(null);
  const refHora = useRef(null);
  const refJustificacion = useRef(null);

  const pacientes = usePacientesBusqueda(paciente ? '' : busqueda);
  // H-4: traemos el catálogo vigente completo (el servidor ya filtra por vigencia y categoría
  // en GET /menus-dietas) y agrupamos adicional/dieta en el cliente a propósito. La franja de
  // entrega la elige el usuario de forma reactiva en este mismo formulario; refiltrar en el
  // servidor por cada cambio de franja añadiría viajes de red sin reducir el payload (el
  // catálogo del día es pequeño y acotado). El servidor sigue siendo la fuente de verdad: revalida
  // vigencia, categoría y franja al registrar la petición.
  const catalogo = useMenusDietas({ vigente: true });
  const franjasDia = useFranjas(hoy);
  const listaFranjas = useMemo(() => franjasDia.data?.elementos ?? [], [franjasDia.data]);
  const registrar = useRegistrarPeticion();

  const items = catalogo.data?.elementos ?? [];
  const producto = items.find((i) => String(i.id) === menuId) ?? null;
  const esDieta = producto?.categoria === 'dieta';
  const tope = esDieta ? 1 : (producto?.cantidad_maxima ?? null);

  // Franja a la que iría la entrega, para ofrecer solo las dietas que se sirven en ella.
  const franjaDeEntrega =
    entregaTipo === 'franja'
      ? listaFranjas.find((f) => String(f.id) === franjaId)
      : entregaTipo === 'hora' && hora
        ? franjaQueContiene(listaFranjas, hora)
        : entregaTipo === 'ahora'
          ? franjaQueContiene(listaFranjas, ahora)
          : null;
  const adicionales = items.filter((i) => i.categoria === 'adicional' && !i.sin_servicio);
  const dietas = items.filter(
    (i) =>
      i.categoria === 'dieta' &&
      !i.sin_servicio &&
      (!franjaDeEntrega || (i.franjas ?? []).includes(franjaDeEntrega.id))
  );
  const sinAhora = esDieta ? motivoSinAhoraParaDieta(listaFranjas, ahora) : null;
  // D2: un adicional pide una franja que no ha empezado; una dieta, una normal que no ha terminado.
  const franjasElegibles = listaFranjas.filter((f) =>
    esDieta
      ? f.tipo === 'normal' && ahora < (f.hasta === '23:59' ? '24:00' : f.hasta)
      : ahora < f.desde
  );

  const hayCambios =
    !creada && Boolean(menuId || entregaTipo || justificacion || (!state?.paciente && paciente));

  // D6: la justificación viaja dentro de `datos`. En el primer intento la pone `enviar`; al
  // confirmar, `confirmar({ justificacion })` la fusiona con el valor actual del formulario
  // (ver `useAccionConConfirmacion`). Si la dieta de la lista ya se envió y falta la
  // justificación, el 409 se convierte en un error de campo: se pide y el usuario reintenta.
  const accion = useAccionConConfirmacion(async (datos, { claveIdempotencia, confirmar }) => {
    try {
      return await registrar.mutateAsync({ datos, claveIdempotencia, confirmar });
    } catch (err) {
      if (
        err?.codigo === 'requiere_confirmacion' &&
        err.efectos?.dieta_ya_enviada &&
        !datos.justificacion
      ) {
        throw new ErrorApi(400, {
          error: {
            codigo: 'datos_invalidos',
            mensaje: 'La dieta de la lista ya se envió: escribe la justificación.',
            campos: {
              justificacion:
                'Obligatoria: la dieta de la lista ya se envió. Escríbela y registra de nuevo.',
            },
          },
        });
      }
      throw err;
    }
  });

  useEffect(() => {
    if (creada) navegar(base, { state: { resaltadoId: creada.id } });
  }, [creada, base, navegar]);

  const pendiente = accion.confirmacionPendiente;

  const terminar = (res) => {
    if (!res) return;
    notificar({
      mensaje: res.novedad_creada
        ? 'Petición registrada · se creó una novedad para revisión'
        : 'Petición registrada',
    });
    setCreada(res);
  };

  const manejarError = (err) => {
    if (err?.estado === 400) {
      const { campos, resumen: texto } = erroresDeCampo(err, {
        paciente_id: refPaciente,
        menu_dieta_id: refProducto,
        cantidad: refCantidad,
        entrega_tipo: refEntrega,
        franja_id: refFranja,
        hora_entrega: refHora,
        justificacion: refJustificacion,
      });
      setErrores(campos);
      setResumen(texto);
      return;
    }
    setErrores({});
    setResumen(err?.message ?? 'No se pudo registrar la petición.');
  };

  const enviar = async (evento) => {
    evento.preventDefault();
    setErrores({});
    setResumen(null);
    const datos = {
      paciente_id: paciente?.id,
      menu_dieta_id: menuId ? Number(menuId) : undefined,
      cantidad: Number(cantidad),
      entrega_tipo: entregaTipo || undefined,
      ...(entregaTipo === 'franja' && franjaId ? { franja_id: Number(franjaId) } : {}),
      ...(entregaTipo === 'hora' && hora ? { hora_entrega: instanteBogota(hoy, hora) } : {}),
      ...(justificacion.trim() ? { justificacion: justificacion.trim() } : {}),
    };
    try {
      terminar(await accion.lanzar(datos));
    } catch (err) {
      manejarError(err);
    }
  };

  const confirmar = async () => {
    try {
      // D6: fusiona la justificación actual del formulario sobre el argumento guardado.
      terminar(await accion.confirmar({ justificacion: justificacion.trim() || undefined }));
    } catch (err) {
      accion.cancelar();
      manejarError(err);
    }
  };

  const elegirProducto = (valor) => {
    setMenuId(valor);
    const nuevo = items.find((i) => String(i.id) === valor);
    if (nuevo?.categoria === 'dieta') setCantidad('1');
    if (nuevo?.categoria !== 'dieta') setJustificacion('');
  };

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={base}
      horario="Visible"
      franjas={listaFranjas
        .filter((f) => f.tipo === 'normal')
        .map((f) => ({
          id: f.id,
          nombre: f.nombre,
          hora: f.desde,
          actual: franjaQueContiene([f], ahora) !== null,
        }))}
      migas={[{ texto: 'Peticiones extra', a: base }, { texto: 'Nueva petición extra' }]}
      titulo="Nueva petición extra"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <SalirSinGuardar hayCambios={hayCambios} />
      <form onSubmit={enviar} noValidate>
        {resumen ? <Aviso tipo="Error" titulo={resumen} /> : null}

        <Seccion titulo="Paciente">
          {paciente ? (
            <div className={estilos.pacienteElegido}>
              <p className="texto-cuerpo-fuerte">{textoPaciente(paciente)}</p>
              {!state?.paciente ? (
                <Boton tipo="Secundario" texto="Cambiar" alHacerClic={() => setPaciente(null)} />
              ) : null}
            </div>
          ) : (
            <>
              <CampoTexto
                etiqueta="Cama"
                valor={busqueda}
                alCambiar={setBusqueda}
                placeholder="Cama, nombre o historia clínica"
                mensajeError={errores.paciente_id}
                nombre="paciente_busqueda"
                ref={refPaciente}
              />
              {pacientes.data?.elementos?.length ? (
                <div
                  role="listbox"
                  aria-label="Pacientes encontrados"
                  className={estilos.resultados}
                >
                  {pacientes.data.elementos.map((p) => (
                    <OpcionLista
                      key={p.id}
                      titulo={textoPaciente(p)}
                      descripcion={p.historia_clinica}
                      alHacerClic={() => {
                        setPaciente(p);
                        setBusqueda('');
                      }}
                    />
                  ))}
                </div>
              ) : busqueda.trim().length >= 2 && pacientes.isSuccess ? (
                <p className="texto-secundario">Sin pacientes en el último censo con ese dato.</p>
              ) : null}
            </>
          )}
        </Seccion>

        <Seccion titulo="Pedido">
          <div className={estilos.formulario}>
            <Selector
              etiqueta="Producto o cambio"
              valor={menuId}
              alCambiar={elegirProducto}
              mensajeError={errores.menu_dieta_id}
              nombre="menu_dieta_id"
              ref={refProducto}
            >
              <option value="">Elige un producto</option>
              <optgroup label="Adicionales">
                {adicionales.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.nombre}
                  </option>
                ))}
              </optgroup>
              <optgroup label="Cambio de dieta">
                {dietas.map((i) => (
                  <option key={i.id} value={i.id}>
                    {i.nombre}
                  </option>
                ))}
              </optgroup>
            </Selector>
            <CampoTexto
              etiqueta="Cantidad"
              tipo="number"
              min={1}
              max={tope ?? undefined}
              valor={cantidad}
              alCambiar={setCantidad}
              deshabilitado={esDieta}
              ayuda={
                esDieta
                  ? 'Una dieta se pide de a una.'
                  : tope
                    ? `Máximo ${tope} por petición.`
                    : undefined
              }
              mensajeError={errores.cantidad}
              nombre="cantidad"
              ref={refCantidad}
            />
            <Selector
              etiqueta="Hora de entrega"
              valor={entregaTipo}
              alCambiar={(v) => {
                setEntregaTipo(v);
                setFranjaId('');
                setHora('');
              }}
              ayuda={sinAhora ?? undefined}
              mensajeError={errores.entrega_tipo}
              nombre="entrega_tipo"
              ref={refEntrega}
            >
              <option value="">Elige cuándo</option>
              <option value="ahora" disabled={Boolean(sinAhora)}>
                Ahora
              </option>
              <option value="franja">En una franja</option>
              <option value="hora">A una hora</option>
            </Selector>
            {entregaTipo === 'franja' ? (
              <Selector
                etiqueta="Franja"
                valor={franjaId}
                alCambiar={setFranjaId}
                opciones={franjasElegibles.map((f) => ({
                  valor: String(f.id),
                  etiqueta: `${f.nombre} · ${f.desde}`,
                }))}
                placeholder="Elige la franja"
                mensajeError={errores.franja_id}
                nombre="franja_id"
                ref={refFranja}
              />
            ) : null}
            {entregaTipo === 'hora' ? (
              <CampoTexto
                etiqueta="Hora"
                tipo="time"
                valor={hora}
                alCambiar={setHora}
                mensajeError={errores.hora_entrega}
                nombre="hora_entrega"
                ref={refHora}
              />
            ) : null}
            {esDieta ? (
              <CampoTexto
                etiqueta="Justificación"
                valor={justificacion}
                alCambiar={setJustificacion}
                ayuda="Obligatoria si la dieta de la lista ya se envió."
                opcional
                maxLength={500}
                mensajeError={errores.justificacion}
                nombre="justificacion"
                ref={refJustificacion}
              />
            ) : null}
          </div>
        </Seccion>

        <div className={estilos.acciones}>
          <Boton tipo="Secundario" texto="Cancelar" alHacerClic={() => navegar(base)} />
          <Boton
            tipo="Primario"
            type="submit"
            texto="Registrar petición"
            deshabilitado={accion.cargando}
          />
        </div>
      </form>

      <DialogoConfirmacion
        abierto={Boolean(pendiente)}
        titulo="¿Registrar el cambio de dieta?"
        mensaje={pendiente?.mensaje ?? ''}
        textoConfirmar="Sí, registrar"
        alCancelar={accion.cancelar}
        alConfirmar={confirmar}
      >
        <ListaEfectos
          titulo="Dietas de la lista que se reemplazan"
          elementos={pendiente?.efectos?.dietas_reemplazadas}
          texto={(d) => `${d.dieta ?? `Dieta #${d.id}`} · registro ${d.registro}`}
        />
        <ListaEfectos
          titulo="Adicionales de la lista que se cancelan"
          elementos={pendiente?.efectos?.observaciones_canceladas}
          texto={(o) => o.producto ?? `Adicional #${o.id}`}
        />
        <ListaEfectos
          titulo="Peticiones que se cancelan"
          elementos={pendiente?.efectos?.peticiones_canceladas}
          texto={(p) => p.producto ?? `Petición #${p.id}`}
        />
        {pendiente?.efectos?.dieta_ya_enviada ? (
          <Aviso
            tipo="Atencion"
            titulo="La dieta de la lista ya se envió"
            detalle={`Justificación: ${justificacion.trim()}`}
          />
        ) : null}
      </DialogoConfirmacion>
    </Pantalla>
  );
}
