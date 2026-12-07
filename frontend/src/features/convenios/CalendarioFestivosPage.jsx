import { useMemo, useRef, useState } from 'react';
import { ConPermiso } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  DialogoConfirmacion,
  Seccion,
  Selector,
  Tabla,
  useEstadoDeConsulta,
  useNotificaciones,
} from '../../components/ui/index.js';
import { formatearFechaLarga } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import {
  anioActualBogota,
  claveIdempotenciaAleatoria,
  formatearErrorApi,
  useDeshabilitarFestivo,
  useFestivos,
  useGuardarFestivo,
} from './api.js';
import estilos from './Convenios.module.css';

function construirOpcionesAnios(anioBase) {
  const opciones = [];
  for (let a = anioBase - 1; a <= anioBase + 4; a += 1) {
    opciones.push({ valor: String(a), etiqueta: String(a) });
  }
  return opciones;
}

export function CalendarioFestivosPage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;
  const { notificar } = useNotificaciones();

  const anioBase = anioActualBogota();
  const opcionesAnios = useMemo(() => construirOpcionesAnios(anioBase), [anioBase]);

  const [anio, setAnio] = useState(String(anioBase));
  const [incluirInactivos, setIncluirInactivos] = useState(false);
  const [mostrandoForm, setMostrandoForm] = useState(false);
  const [fechaFija, setFechaFija] = useState(false);
  const [fecha, setFecha] = useState('');
  const [nombre, setNombre] = useState('');
  const [motivo, setMotivo] = useState('');
  const [errorForm, setErrorForm] = useState(null);
  const [festivoADeshabilitar, setFestivoADeshabilitar] = useState(null);
  const [motivoDeshabilitar, setMotivoDeshabilitar] = useState('');
  const [errorDialogo, setErrorDialogo] = useState(null);

  const claveGuardarRef = useRef(claveIdempotenciaAleatoria('fest-guardar'));
  const claveDeshabilitarRef = useRef(claveIdempotenciaAleatoria('fest-deshab'));

  const consulta = useFestivos(Number(anio), incluirInactivos);
  const estadoConsulta = useEstadoDeConsulta(consulta, {
    estaVacio: (d) => !d?.elementos?.length,
    tituloVacio: `Sin festivos registrados para ${anio}`,
    descripcionVacio: 'Puedes agregar los festivos oficiales del año desde el botón superior.',
  });

  const mutGuardar = useGuardarFestivo();
  const mutDeshabilitar = useDeshabilitarFestivo();

  const abrirNuevo = () => {
    setFecha(`${anio}-01-01`);
    setNombre('');
    setMotivo('');
    setFechaFija(false);
    setErrorForm(null);
    claveGuardarRef.current = claveIdempotenciaAleatoria('fest-guardar');
    setMostrandoForm(true);
  };

  const abrirEditar = (fila) => {
    setFecha(fila.fecha);
    setNombre(fila.nombre);
    setMotivo('');
    setFechaFija(true);
    setErrorForm(null);
    claveGuardarRef.current = claveIdempotenciaAleatoria('fest-guardar');
    setMostrandoForm(true);
  };

  const alGuardar = async (e) => {
    e.preventDefault();
    setErrorForm(null);
    if (!fecha || nombre.trim().length < 2 || motivo.trim().length < 3) {
      setErrorForm('Completa fecha, nombre (mín. 2 caracteres) y motivo (mín. 3 caracteres).');
      return;
    }
    try {
      await mutGuardar.mutateAsync({
        datos: { fecha, nombre: nombre.trim(), motivo: motivo.trim() },
        claveIdempotencia: claveGuardarRef.current,
      });
      claveGuardarRef.current = claveIdempotenciaAleatoria('fest-guardar');
      setMostrandoForm(false);
      notificar({ mensaje: 'Festivo guardado' });
    } catch (err) {
      setErrorForm(formatearErrorApi(err, 'No se pudo guardar el festivo.'));
    }
  };

  const alConfirmarDeshabilitar = async () => {
    if (!festivoADeshabilitar) return;
    setErrorDialogo(null);
    if (motivoDeshabilitar.trim().length < 3) {
      setErrorDialogo('El motivo para deshabilitar es obligatorio (mínimo 3 caracteres).');
      return;
    }
    try {
      await mutDeshabilitar.mutateAsync({
        fecha: festivoADeshabilitar.fecha,
        motivo: motivoDeshabilitar.trim(),
        claveIdempotencia: claveDeshabilitarRef.current,
      });
      claveDeshabilitarRef.current = claveIdempotenciaAleatoria('fest-deshab');
      setFestivoADeshabilitar(null);
      setMotivoDeshabilitar('');
      setErrorDialogo(null);
      notificar({ mensaje: 'Festivo deshabilitado' });
    } catch (err) {
      setErrorDialogo(formatearErrorApi(err, 'No se pudo deshabilitar el festivo.'));
    }
  };

  const columnas = [
    {
      clave: 'fecha_larga',
      titulo: 'Fecha',
      render: (fila) => formatearFechaLarga(fila.fecha),
    },
    { clave: 'nombre', titulo: 'Nombre del festivo' },
    {
      clave: 'estado_texto',
      titulo: 'Estado',
      render: (fila) => (
        <span className={fila.activo ? estilos.estadoVigente : estilos.estadoTerminado}>
          {fila.activo ? 'Activo' : 'Deshabilitado'}
        </span>
      ),
    },
    {
      clave: 'acciones',
      titulo: 'Acciones',
      render: (fila) => (
        <ConPermiso codigo="festivos.editar">
          <div className={estilos.accionesCelda}>
            <Boton
              tipo="Secundario"
              texto={fila.activo ? 'Editar nombre' : 'Reactivar'}
              alHacerClic={() => abrirEditar(fila)}
            />
            {fila.activo ? (
              <Boton
                tipo="Alerta"
                texto="Deshabilitar"
                alHacerClic={() => {
                  setErrorForm(null);
                  setErrorDialogo(null);
                  setMotivoDeshabilitar('');
                  claveDeshabilitarRef.current = claveIdempotenciaAleatoria('fest-deshab');
                  setFestivoADeshabilitar(fila);
                }}
              />
            ) : null}
          </div>
        </ConPermiso>
      ),
    },
  ];

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual ?? '/docencia/festivos'}
      horario="NoAplica"
      migas={[{ texto: 'Calendario de festivos' }]}
      titulo="Calendario de festivos"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      {errorForm ? (
        <Aviso tipo="Error" titulo="No se pudo completar la operación" detalle={errorForm} />
      ) : null}

      {mostrandoForm ? (
        <Seccion titulo={fechaFija ? 'Editar o reactivar festivo' : 'Agregar festivo'}>
          <form onSubmit={alGuardar} className={estilos.formulario}>
            <div className={estilos.rejilla}>
              <CampoTexto
                etiqueta="Fecha"
                fecha
                valor={fecha}
                alCambiar={setFecha}
                deshabilitado={fechaFija}
                nombre="fecha"
              />
              <CampoTexto
                etiqueta="Nombre del festivo"
                valor={nombre}
                alCambiar={setNombre}
                placeholder="Ej. Corpus Christi"
                nombre="nombre"
              />
            </div>
            <CampoTexto
              etiqueta="Motivo"
              valor={motivo}
              alCambiar={setMotivo}
              placeholder="Ej. Ajuste de calendario oficial"
              nombre="motivo"
            />
            <div className={estilos.filaBotones}>
              <Boton
                tipo="Primario"
                type="submit"
                texto="Guardar festivo"
                deshabilitado={mutGuardar.isPending}
              />
              <Boton
                tipo="Secundario"
                texto="Cancelar"
                alHacerClic={() => setMostrandoForm(false)}
              />
            </div>
          </form>
        </Seccion>
      ) : null}

      <Seccion titulo={`Festivos de Colombia · ${anio}`}>
        <div className={estilos.barraAcciones}>
          <Selector
            etiqueta="Año"
            valor={anio}
            alCambiar={setAnio}
            opciones={opcionesAnios}
            nombre="anio"
          />
          <Boton
            tipo="Secundario"
            texto={incluirInactivos ? 'Ocultar deshabilitados' : 'Mostrar deshabilitados'}
            alHacerClic={() => setIncluirInactivos((v) => !v)}
          />
          <ConPermiso codigo="festivos.editar">
            <Boton tipo="Primario" texto="Agregar festivo" alHacerClic={abrirNuevo} />
          </ConPermiso>
        </div>

        {!estadoConsulta.listo ? (
          estadoConsulta.elemento
        ) : (
          <Tabla
            columnas={columnas}
            filas={consulta.data.elementos.map((f) => ({
              ...f,
              id: f.fecha,
              fecha_larga: formatearFechaLarga(f.fecha),
              estado_texto: f.activo ? 'Activo' : 'Deshabilitado',
            }))}
            mapearAMovil={(fila) => ({
              titulo: fila.nombre,
              detalle: formatearFechaLarga(fila.fecha),
              valor: fila.activo ? 'Activo' : 'Deshabilitado',
            })}
          />
        )}
      </Seccion>

      <DialogoConfirmacion
        abierto={Boolean(festivoADeshabilitar)}
        titulo="Deshabilitar festivo"
        mensaje={`El festivo del ${festivoADeshabilitar ? formatearFechaLarga(festivoADeshabilitar.fecha) : ''} (${festivoADeshabilitar?.nombre ?? ''}) dejará de contarse como festivo y pasará a estado deshabilitado.`}
        textoConfirmar="Sí, deshabilitar"
        tipoConfirmar="Alerta"
        alCancelar={() => {
          setErrorDialogo(null);
          setFestivoADeshabilitar(null);
        }}
        alConfirmar={alConfirmarDeshabilitar}
      >
        {errorDialogo ? (
          <Aviso tipo="Error" titulo="No se pudo deshabilitar" detalle={errorDialogo} />
        ) : null}
        <CampoTexto
          etiqueta="Motivo"
          valor={motivoDeshabilitar}
          alCambiar={setMotivoDeshabilitar}
          placeholder="Ej. Fecha ingresada por error"
          nombre="motivo_deshabilitar"
        />
      </DialogoConfirmacion>
    </Pantalla>
  );
}
