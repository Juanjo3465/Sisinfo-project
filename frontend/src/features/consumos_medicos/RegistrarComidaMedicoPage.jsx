import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router';
import { erroresDeCampo } from '../../api/ayudas.js';
import { Pantalla, SalirSinGuardar } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  OpcionLista,
  Seccion,
  Selector,
  useNotificaciones,
} from '../../components/ui/index.js';
import { Campana } from '../inicio/index.js';
import {
  claveIdempotenciaAleatoria,
  hoyBogotaIso,
  useBuscarMedicos,
  useFestivosAnio,
  useFranjasMedicosDia,
  useMenusMedicosCatalogo,
  useRegistrarComidaMedico,
} from './api.js';
import estilos from './ConsumosMedicos.module.css';

function esFinDeSemanaIso(fechaIso) {
  if (!fechaIso || !/^\d{4}-\d{2}-\d{2}$/.test(fechaIso)) return false;
  const dia = new Date(`${fechaIso}T12:00:00Z`).getUTCDay();
  return dia === 0 || dia === 6;
}

function evaluarAvisoPrevio(medico, fechaIso, franjaId, festivosSet) {
  if (!medico) return null;
  const conv = medico.convenio;
  if (!conv || conv.estado !== 'vigente') {
    return {
      tipo: 'Atencion',
      titulo: 'Médico sin convenio vigente en este mes',
      detalle:
        'La comida se guardará como «Sin convenio» y no será liquidable automáticamente. Debes indicar el menú servido (supuesto S-40).',
    };
  }
  if (!franjaId) return null;
  const fid = Number(franjaId);
  const esFestivo = Boolean(fechaIso && festivosSet?.has(fechaIso));
  if (esFinDeSemanaIso(fechaIso) || esFestivo) {
    const autorizada = (conv.fechas_especiales ?? []).some(
      (fe) => fe.fecha === fechaIso && Number(fe.franja_id) === fid
    );
    if (!autorizada) {
      return {
        tipo: 'Atencion',
        titulo: esFestivo
          ? 'Fecha fuera de convenio (festivo sin fecha especial)'
          : 'Fecha fuera de convenio (fin de semana sin fecha especial)',
        detalle:
          'Esta fecha no está autorizada como fecha especial para la franja elegida. Se guardará como «Fuera de fecha» y no consumirá cupo hábil.',
      };
    }
    return null;
  }
  const cupo = (conv.cupos ?? []).find((c) => Number(c.franja_id) === fid);
  if (!cupo || cupo.restantes <= 0) {
    return {
      tipo: 'Atencion',
      titulo: 'Cupo del mes alcanzado',
      detalle:
        'El médico ya alcanzó o no tiene cupo en esta franja para días hábiles. La comida se guardará como «Sobre límite».',
    };
  }
  return null;
}

export function RegistrarComidaMedicoPage({ sesion, rolBase, menu, alSalir, tema, alCambiarTema }) {
  const navegar = useNavigate();
  const { notificar } = useNotificaciones();

  const [busqueda, setBusqueda] = useState('');
  const [medicoSeleccionado, setMedicoSeleccionado] = useState(null);
  const [fecha, setFecha] = useState(hoyBogotaIso());
  const [franjaId, setFranjaId] = useState('');
  const [menuDietaId, setMenuDietaId] = useState('');
  const [errores, setErrores] = useState({});
  const [avisoError, setAvisoError] = useState(null);
  const [hayCambios, setHayCambios] = useState(false);
  const [guardadoId, setGuardadoId] = useState(null);

  const claveIdemRef = useRef(claveIdempotenciaAleatoria('comida-medico'));
  const refMedico = useRef(null);
  const refFecha = useRef(null);
  const refFranja = useRef(null);
  const refMenu = useRef(null);

  const mesConsulta = fecha && /^\d{4}-\d{2}/.test(fecha) ? fecha.slice(0, 7) : undefined;
  const anioConsulta = fecha && /^\d{4}/.test(fecha) ? Number(fecha.slice(0, 4)) : undefined;
  const consultaMedicos = useBuscarMedicos({
    q: busqueda.trim() || undefined,
    mes: mesConsulta,
    limite: 20,
  });
  const consultaFranjas = useFranjasMedicosDia(fecha);
  const consultaFestivos = useFestivosAnio(anioConsulta);
  const consultaMenus = useMenusMedicosCatalogo(franjaId ? Number(franjaId) : undefined);
  const mutCrear = useRegistrarComidaMedico();

  const renovarClaveIdempotencia = () => {
    claveIdemRef.current = claveIdempotenciaAleatoria('comida-medico');
  };

  useEffect(() => {
    if (guardadoId) {
      navegar(`/hoteleria/medicos/comidas/${guardadoId}`, { replace: true });
    }
  }, [guardadoId, navegar]);

  const medicoActual = useMemo(() => {
    if (!medicoSeleccionado) return null;
    const lista = consultaMedicos.data?.elementos ?? [];
    return lista.find((m) => m.id === medicoSeleccionado.id) ?? medicoSeleccionado;
  }, [medicoSeleccionado, consultaMedicos.data]);

  const convenioVigente = medicoActual?.convenio?.estado === 'vigente';
  const avisoPrevio = evaluarAvisoPrevio(medicoActual, fecha, franjaId, consultaFestivos.data);

  const opcionesFranjas = (consultaFranjas.data ?? []).map((f) => ({
    valor: String(f.id),
    etiqueta: `${f.nombre} (${f.desde} – ${f.hasta})`,
  }));

  const opcionesMenus = (consultaMenus.data?.elementos ?? []).map((m) => ({
    valor: String(m.id),
    etiqueta: m.nombre,
  }));

  const alGuardar = async (e) => {
    e.preventDefault();
    const errsLocales = {};
    if (!medicoActual) errsLocales.medico_id = 'Selecciona un médico.';
    if (!fecha) errsLocales.fecha = 'Indica la fecha de la comida.';
    if (!franjaId) errsLocales.franja_id = 'Selecciona una franja de médicos.';
    if (medicoActual && !convenioVigente && !menuDietaId) {
      errsLocales.menu_dieta_id =
        'Sin convenio vigente debes seleccionar explícitamente el menú servido.';
    }
    if (Object.keys(errsLocales).length > 0) {
      setErrores(errsLocales);
      return;
    }

    setErrores({});
    setAvisoError(null);
    try {
      const cuerpo = {
        medico_id: medicoActual.id,
        fecha,
        franja_id: Number(franjaId),
        menu_dieta_id: menuDietaId ? Number(menuDietaId) : null,
      };
      const creada = await mutCrear.mutateAsync({
        cuerpo,
        claveIdempotencia: claveIdemRef.current,
      });
      setHayCambios(false);
      notificar({ mensaje: 'Comida de médico registrada' });
      setGuardadoId(creada.id);
    } catch (err) {
      const codigo = err?.codigo;
      if (codigo === 'periodo_en_revision' || codigo === 'periodo_aprobado') {
        setAvisoError({
          tipo: 'Alerta',
          titulo:
            codigo === 'periodo_aprobado' ? 'Periodo aprobado' : 'Periodo cerrado en revisión',
          detalle:
            codigo === 'periodo_aprobado'
              ? 'No se pueden registrar comidas en un periodo ya aprobado.'
              : 'El periodo está en revisión: registra comidas faltantes mediante carga de contingencia (PC-03) o ajuste del líder de hotelería.',
        });
        return;
      }
      if (codigo === 'ya_existe' || codigo === 'tarea_en_curso') {
        setAvisoError({
          tipo: 'Atencion',
          titulo: 'No se pudo registrar la comida',
          detalle: err.message,
        });
        return;
      }
      const { campos, resumen } = erroresDeCampo(err, {
        medico_id: refMedico,
        fecha: refFecha,
        franja_id: refFranja,
        menu_dieta_id: refMenu,
      });
      setErrores(campos);
      if (resumen) {
        setAvisoError({ tipo: 'Alerta', titulo: 'Revisa los datos', detalle: resumen });
      }
    }
  };

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual="/hoteleria/medicos/comidas"
      horario="Visible"
      migas={[
        { texto: 'Comidas de médicos', a: '/hoteleria/medicos/comidas' },
        { texto: 'Nueva comida de médico' },
      ]}
      titulo="Nueva comida de médico"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <SalirSinGuardar hayCambios={hayCambios && !guardadoId} />

      <form className={estilos.formulario} onSubmit={alGuardar} noValidate>
        {avisoError ? (
          <Aviso tipo={avisoError.tipo} titulo={avisoError.titulo} detalle={avisoError.detalle} />
        ) : null}

        <Seccion titulo="1. Buscar médico">
          <CampoTexto
            ref={refMedico}
            etiqueta="Buscar médico"
            placeholder="Nombre o número de documento"
            valor={busqueda}
            mensajeError={errores.medico_id}
            alCambiar={(v) => {
              setBusqueda(v);
              setHayCambios(true);
            }}
          />

          <div className={estilos.listaResultados} role="listbox" aria-label="Médicos encontrados">
            {(consultaMedicos.data?.elementos ?? []).map((med) => {
              const seleccionado = medicoActual?.id === med.id;
              const descConv =
                med.convenio?.estado === 'vigente'
                  ? `Convenio vigente (${med.convenio.tipo_menu}) · ${med.convenio.cupos
                      .map((c) => `${c.franja_nombre}: ${c.usadas}/${c.cantidad}`)
                      .join(', ')}`
                  : 'Sin convenio vigente en este mes';
              return (
                <OpcionLista
                  key={med.id}
                  titulo={`${med.nombre_completo} · ${med.documento}`}
                  descripcion={descConv}
                  seleccionada={seleccionado}
                  alHacerClic={() => {
                    setMedicoSeleccionado(med);
                    setErrores((prev) => ({ ...prev, medico_id: undefined }));
                    setHayCambios(true);
                    renovarClaveIdempotencia();
                  }}
                />
              );
            })}
          </div>
        </Seccion>

        {avisoPrevio ? (
          <Aviso
            tipo={avisoPrevio.tipo}
            titulo={avisoPrevio.titulo}
            detalle={avisoPrevio.detalle}
          />
        ) : null}

        <Seccion titulo="2. Datos de la comida">
          <div className={estilos.rejilla}>
            <CampoTexto
              ref={refFecha}
              etiqueta="Fecha"
              tipo="date"
              valor={fecha}
              mensajeError={errores.fecha}
              alCambiar={(v) => {
                setFecha(v);
                setHayCambios(true);
                renovarClaveIdempotencia();
              }}
            />
            <Selector
              ref={refFranja}
              etiqueta="Franja"
              valor={franjaId}
              mensajeError={errores.franja_id}
              opciones={opcionesFranjas}
              placeholder="Selecciona una franja"
              alCambiar={(v) => {
                setFranjaId(v);
                setMenuDietaId('');
                setHayCambios(true);
                renovarClaveIdempotencia();
              }}
            />
            <Selector
              ref={refMenu}
              etiqueta={
                convenioVigente ? 'Menú (opcional: usa el del convenio)' : 'Menú (obligatorio)'
              }
              valor={menuDietaId}
              mensajeError={errores.menu_dieta_id}
              opciones={opcionesMenus}
              placeholder={
                convenioVigente
                  ? `Usar menú del convenio (${medicoActual?.convenio?.tipo_menu ?? 'normal'})`
                  : 'Selecciona el menú servido'
              }
              deshabilitado={!franjaId}
              alCambiar={(v) => {
                setMenuDietaId(v);
                setHayCambios(true);
                renovarClaveIdempotencia();
              }}
            />
          </div>

          <div className={estilos.pieFormulario}>
            <Boton
              tipo="Secundario"
              texto="Cancelar"
              alHacerClic={() => navegar('/hoteleria/medicos/comidas')}
            />
            <Boton
              tipo="Primario"
              texto={mutCrear.isPending ? 'Guardando…' : 'Guardar'}
              type="submit"
              deshabilitado={mutCrear.isPending}
            />
          </div>
        </Seccion>
      </form>
    </Pantalla>
  );
}
