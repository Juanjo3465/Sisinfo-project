import { useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router';
import { erroresDeCampo } from '../../api/ayudas.js';
import { Pantalla, SalirSinGuardar } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  ParesClaveValor,
  Seccion,
  Selector,
  Tabla,
  useEstadoDeConsulta,
  useNotificaciones,
} from '../../components/ui/index.js';
import { formatearFechaLarga, formatearHora } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import {
  etiquetaCampoCambio,
  etiquetaEstadoConvenio,
  etiquetaOrigenComida,
  useComidaMedico,
  useEditarComidaMedico,
  useFranjasMedicosDia,
  useMenusMedicosCatalogo,
} from './api.js';
import estilos from './ConsumosMedicos.module.css';

export function DetalleEditarComidaMedicoPage({
  sesion,
  rolBase,
  menu,
  alSalir,
  tema,
  alCambiarTema,
}) {
  const { id } = useParams();
  const navegar = useNavigate();
  const { notificar } = useNotificaciones();

  const consulta = useComidaMedico(id);
  const estadoConsulta = useEstadoDeConsulta(consulta);
  const comida = consulta.data;

  const [fechaEditada, setFechaEditada] = useState(null);
  const [franjaEditada, setFranjaEditada] = useState(null);
  const [menuEditado, setMenuEditado] = useState(null);
  const [motivo, setMotivo] = useState('');
  const [errores, setErrores] = useState({});
  const [avisoError, setAvisoError] = useState(null);
  const [hayCambios, setHayCambios] = useState(false);

  const refFecha = useRef(null);
  const refFranja = useRef(null);
  const refMenu = useRef(null);
  const refMotivo = useRef(null);

  const fecha = fechaEditada ?? comida?.fecha ?? '';
  const franjaId = franjaEditada ?? (comida?.franja_id ? String(comida.franja_id) : '');
  const menuDietaId = menuEditado ?? (comida?.menu_dieta_id ? String(comida.menu_dieta_id) : '');

  const consultaFranjas = useFranjasMedicosDia(fecha || comida?.fecha);
  const consultaMenus = useMenusMedicosCatalogo(franjaId ? Number(franjaId) : comida?.franja_id);
  const mutEditar = useEditarComidaMedico(id);

  const opcionesFranjas = (consultaFranjas.data ?? []).map((f) => ({
    valor: String(f.id),
    etiqueta: `${f.nombre} (${f.desde} – ${f.hasta})`,
  }));

  const VALOR_MENU_CONVENIO = '__convenio__';

  const opcionesMenus = [
    { valor: VALOR_MENU_CONVENIO, etiqueta: 'Usar menú del convenio' },
    ...(consultaMenus.data?.elementos ?? []).map((m) => ({
      valor: String(m.id),
      etiqueta: m.nombre,
    })),
  ];

  const alGuardar = async (e) => {
    e.preventDefault();
    if (!comida || comida.anulada) return;
    if (motivo.trim().length < 3) {
      setErrores({ motivo: 'El motivo es obligatorio (mínimo 3 caracteres).' });
      return;
    }

    setErrores({});
    setAvisoError(null);
    try {
      const cuerpo = {
        version: comida.version,
        motivo: motivo.trim(),
      };
      if (fechaEditada !== null) {
        cuerpo.fecha = fechaEditada || undefined;
      }
      if (franjaEditada !== null) {
        cuerpo.franja_id = franjaEditada ? Number(franjaEditada) : undefined;
      }
      if (menuEditado === VALOR_MENU_CONVENIO) {
        cuerpo.menu_dieta_id = null;
      } else if (menuEditado !== null && menuEditado !== '') {
        cuerpo.menu_dieta_id = Number(menuEditado);
      }
      await mutEditar.mutateAsync(cuerpo);
      setFechaEditada(null);
      setFranjaEditada(null);
      setMenuEditado(null);
      setHayCambios(false);
      setMotivo('');
      notificar({ mensaje: 'Comida de médico actualizada' });
    } catch (err) {
      const codigo = err?.codigo;
      if (codigo === 'cambio_concurrente') {
        setAvisoError({
          tipo: 'Atencion',
          titulo: 'Cambio concurrente detectado',
          detalle:
            'Otra persona editó esta comida mientras la modificabas. Recargamos los datos actuales.',
        });
        consulta.refetch();
        return;
      }
      if (codigo === 'periodo_en_revision' || codigo === 'periodo_aprobado') {
        setAvisoError({
          tipo: 'Alerta',
          titulo: codigo === 'periodo_aprobado' ? 'Periodo aprobado' : 'Periodo en revisión',
          detalle:
            codigo === 'periodo_aprobado'
              ? 'No se puede modificar una comida de un periodo aprobado.'
              : 'Con el periodo en revisión, los cambios deben realizarse por ajuste del líder de hotelería.',
        });
        return;
      }
      if (codigo === 'tarea_en_curso' || codigo === 'ya_existe') {
        setAvisoError({
          tipo: 'Atencion',
          titulo:
            codigo === 'tarea_en_curso'
              ? 'Periodo en proceso de cierre'
              : 'Ya existe una comida en esa fecha y franja',
          detalle: err.message,
        });
        return;
      }
      const { campos, resumen } = erroresDeCampo(err, {
        fecha: refFecha,
        franja_id: refFranja,
        menu_dieta_id: refMenu,
        motivo: refMotivo,
      });
      setErrores(campos);
      if (resumen) {
        setAvisoError({ tipo: 'Alerta', titulo: 'Revisa los datos', detalle: resumen });
      }
    }
  };

  const columnasCambios = [
    {
      clave: 'en',
      titulo: 'Fecha y hora',
      render: (fila) => `${formatearFechaLarga(fila.en)} ${formatearHora(fila.en)}`,
    },
    {
      clave: 'campo',
      titulo: 'Campo',
      render: (fila) => etiquetaCampoCambio(fila.campo),
    },
    {
      clave: 'anterior',
      titulo: 'Valor anterior',
      render: (fila) => fila.valor_anterior ?? '—',
    },
    {
      clave: 'nuevo',
      titulo: 'Valor nuevo',
      render: (fila) => fila.valor_nuevo ?? '—',
    },
    {
      clave: 'usuario',
      titulo: 'Usuario',
      render: (fila) => fila.usuario_nombre ?? `Usuario #${fila.usuario_id}`,
    },
    {
      clave: 'motivo',
      titulo: 'Motivo',
      render: (fila) => fila.motivo ?? '—',
    },
  ];

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual="/hoteleria/medicos/comidas"
      horario="Oculto"
      migas={[
        { texto: 'Comidas de médicos', a: '/hoteleria/medicos/comidas' },
        { texto: 'Detalle de la comida de médico' },
      ]}
      titulo="Detalle de la comida de médico"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <SalirSinGuardar hayCambios={hayCambios} />

      {!estadoConsulta.listo ? (
        estadoConsulta.elemento
      ) : (
        <div className={estilos.formulario}>
          <Seccion titulo="Resumen del registro">
            <ParesClaveValor
              pares={[
                {
                  clave: 'Médico',
                  valor: (
                    <>
                      <strong>
                        {comida.medico?.nombre_completo ?? `Médico #${comida.medico_id}`}
                      </strong>{' '}
                      ({comida.medico?.documento ?? ''}) ·{' '}
                      <Link
                        to={`/hoteleria/medicos/${comida.medico_id}/comidas`}
                        className={estilos.enlaceTabla}
                      >
                        Comidas del médico
                      </Link>
                    </>
                  ),
                },
                { clave: 'Fecha', valor: formatearFechaLarga(comida.fecha) },
                { clave: 'Franja', valor: comida.franja_nombre ?? `Franja #${comida.franja_id}` },
                {
                  clave: 'Menú',
                  valor: `${comida.menu_dieta_nombre ?? `Menú #${comida.menu_dieta_id}`} (${comida.menu_de_convenio ? 'Del convenio' : 'Digitado'})`,
                },
                {
                  clave: 'Estado convenio',
                  valor: comida.anulada
                    ? 'Anulada'
                    : etiquetaEstadoConvenio(comida.estado_convenio),
                },
                {
                  clave: 'Marcación biométrica',
                  valor:
                    comida.con_marcacion && comida.marcacion
                      ? `Enlazada (${formatearHora(comida.marcacion.marcada_en)})`
                      : 'Sin marcación',
                },
                { clave: 'Liquidable', valor: comida.liquidable ? 'Sí' : 'No' },
                {
                  clave: 'Origen / Registro',
                  valor: `${etiquetaOrigenComida(comida.origen)} · ${comida.registrada_por_nombre ?? ''} (${formatearFechaLarga(comida.registrada_en)})`,
                },
              ]}
            />
          </Seccion>

          <Seccion titulo="Editar comida de médico">
            {comida.anulada ? (
              <Aviso
                tipo="Atencion"
                titulo="Registro anulado"
                detalle="Esta comida de médico fue anulada mediante ajuste y no admite edición."
              />
            ) : (
              <form className={estilos.formulario} onSubmit={alGuardar} noValidate>
                {avisoError ? (
                  <Aviso
                    tipo={avisoError.tipo}
                    titulo={avisoError.titulo}
                    detalle={avisoError.detalle}
                  />
                ) : null}

                <div className={estilos.rejilla}>
                  <CampoTexto
                    ref={refFecha}
                    etiqueta="Fecha"
                    tipo="date"
                    valor={fecha}
                    mensajeError={errores.fecha}
                    alCambiar={(v) => {
                      setFechaEditada(v);
                      setHayCambios(true);
                    }}
                  />
                  <Selector
                    ref={refFranja}
                    etiqueta="Franja"
                    valor={franjaId}
                    mensajeError={errores.franja_id}
                    opciones={opcionesFranjas}
                    alCambiar={(v) => {
                      setFranjaEditada(v);
                      setMenuEditado('');
                      setHayCambios(true);
                    }}
                  />
                  <Selector
                    ref={refMenu}
                    etiqueta="Menú"
                    valor={menuDietaId}
                    mensajeError={errores.menu_dieta_id}
                    opciones={opcionesMenus}
                    alCambiar={(v) => {
                      setMenuEditado(v);
                      setHayCambios(true);
                    }}
                  />
                  <CampoTexto
                    ref={refMotivo}
                    etiqueta="Motivo del cambio"
                    placeholder="Ej.: Corrección según soporte físico"
                    valor={motivo}
                    mensajeError={errores.motivo}
                    alCambiar={(v) => {
                      setMotivo(v);
                      setHayCambios(true);
                    }}
                  />
                </div>

                <div className={estilos.pieFormulario}>
                  <Boton
                    tipo="Secundario"
                    texto="Volver"
                    alHacerClic={() => navegar('/hoteleria/medicos/comidas')}
                  />
                  <Boton
                    tipo="Primario"
                    texto={mutEditar.isPending ? 'Guardando…' : 'Guardar cambios'}
                    type="submit"
                    deshabilitado={mutEditar.isPending}
                  />
                </div>
              </form>
            )}
          </Seccion>

          <Seccion titulo="Historial de cambios">
            {comida.cambios?.length ? (
              <Tabla
                columnas={columnasCambios}
                filas={comida.cambios}
                mapearAMovil={(f) => ({
                  titulo: etiquetaCampoCambio(f.campo),
                  subtitulo: `${formatearFechaLarga(f.en)} · ${f.motivo ?? ''}`,
                })}
              />
            ) : (
              <p className="texto-leyenda">Esta comida no tiene modificaciones registradas.</p>
            )}
          </Seccion>
        </div>
      )}
    </Pantalla>
  );
}
