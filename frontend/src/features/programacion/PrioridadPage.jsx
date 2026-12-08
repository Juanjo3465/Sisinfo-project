import { useState } from 'react';
import {
  Aviso,
  Boton,
  CampoTexto,
  Seccion,
  Selector,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { useClaveIdempotencia } from '../../api/ayudas.js';
import {
  useCrearCriterio,
  useCriterios,
  useEditarCriterio,
  useEditarSeccion,
  useOrdenarCriterios,
  useServicios,
} from './api.js';
import { PantallaProgramacion } from './PantallaProgramacion.jsx';
import estilos from './Programacion.module.css';

function reglaDe(criterio) {
  if (criterio.tipo === 'edad') {
    if (criterio.edad_menor_que != null) return `Menores de ${criterio.edad_menor_que} años`;
    if (criterio.edad_desde != null) return `Desde ${criterio.edad_desde} años`;
    return 'Por edad';
  }
  return criterio.patron_nombre
    ? `Secciones cuyo nombre contiene «${criterio.patron_nombre}»`
    : 'Secciones asignadas';
}

function Criterios({ criterios, motivo, ocupado, alMover, alAlternar, alEditar }) {
  const [editando, setEditando] = useState(null);
  const [nombre, setNombre] = useState('');
  const [patron, setPatron] = useState('');
  const abrirEdicion = (criterio) => {
    setEditando(criterio.id);
    setNombre(criterio.nombre);
    setPatron(criterio.patron_nombre ?? '');
  };
  return (
    <ol className={estilos.lista}>
      {criterios.map((criterio, indice) => (
        <li key={criterio.id} className={estilos.fila}>
          <div>
            <p className="texto-cuerpo-fuerte">
              {indice + 1}. {criterio.nombre}
              {criterio.activo ? '' : ' (inactivo)'}
            </p>
            <p className="texto-secundario">{reglaDe(criterio)}</p>
            {editando === criterio.id ? (
              <div className={estilos.filtros}>
                <CampoTexto
                  etiqueta="Nombre del criterio"
                  valor={nombre}
                  alCambiar={setNombre}
                  mostrarAyuda={false}
                />
                <CampoTexto
                  etiqueta="Las secciones que contengan"
                  valor={patron}
                  alCambiar={setPatron}
                  opcional
                  mostrarAyuda={false}
                />
                <div className={estilos.acciones}>
                  <Boton
                    texto="Guardar criterio"
                    deshabilitado={!nombre.trim() || !motivo || ocupado}
                    alHacerClic={async () => {
                      const ok = await alEditar(criterio, {
                        nombre: nombre.trim(),
                        patron_nombre: patron.trim() || null,
                      });
                      if (ok) setEditando(null);
                    }}
                  />
                  <Boton
                    tipo="Secundario"
                    texto="Cancelar"
                    alHacerClic={() => setEditando(null)}
                  />
                </div>
              </div>
            ) : null}
          </div>
          <div className={estilos.acciones}>
            <Boton
              tipo="Secundario"
              texto="Subir"
              aria-label={`Subir ${criterio.nombre}`}
              deshabilitado={indice === 0 || !motivo || ocupado}
              alHacerClic={() => alMover(indice, -1)}
            />
            <Boton
              tipo="Secundario"
              texto="Bajar"
              aria-label={`Bajar ${criterio.nombre}`}
              deshabilitado={indice === criterios.length - 1 || !motivo || ocupado}
              alHacerClic={() => alMover(indice, 1)}
            />
            {criterio.tipo === 'seccion' ? (
              <Boton
                tipo="Secundario"
                texto="Editar"
                aria-label={`Editar ${criterio.nombre}`}
                deshabilitado={ocupado}
                alHacerClic={() => abrirEdicion(criterio)}
              />
            ) : null}
            <Boton
              tipo="Secundario"
              texto={criterio.activo ? 'Desactivar' : 'Activar'}
              aria-label={`${criterio.activo ? 'Desactivar' : 'Activar'} ${criterio.nombre}`}
              deshabilitado={!motivo || ocupado}
              alHacerClic={() => alAlternar(criterio)}
            />
          </div>
        </li>
      ))}
    </ol>
  );
}

function Secciones({ servicios, criterios, motivo, ocupado, alAsignar }) {
  const opciones = criterios
    .filter((c) => c.tipo === 'seccion' && c.activo)
    .map((c) => ({ valor: String(c.id), etiqueta: c.nombre }));
  const filas = servicios.areas.flatMap((area) =>
    area.servicios.flatMap((servicio) =>
      servicio.secciones.map((seccion) => ({ area, servicio, seccion }))
    )
  );
  if (!filas.length) {
    return (
      <p className="texto-secundario">Todavía no hay secciones. Llegan con el primer censo.</p>
    );
  }
  return (
    <ul className={estilos.lista}>
      {filas.map(({ area, servicio, seccion }) => (
        <li key={seccion.id} className={estilos.fila}>
          <Selector
            etiqueta={`${seccion.codigo} · ${seccion.nombre} (${area.nombre}, piso ${servicio.piso})`}
            valor={seccion.prioridad ? String(seccion.prioridad.id) : ''}
            placeholder="Sin prioridad"
            opciones={opciones}
            deshabilitado={!motivo || ocupado}
            alCambiar={(valor) => alAsignar(seccion, valor ? Number(valor) : null)}
            ayuda={seccion.asignada_a_mano ? 'Asignada a mano' : 'Asignada por el nombre'}
          />
        </li>
      ))}
    </ul>
  );
}

function NuevoCriterio({ motivo, ocupado, alCrear }) {
  const [nombre, setNombre] = useState('');
  const [patron, setPatron] = useState('');
  return (
    <div className={estilos.filtros}>
      <CampoTexto
        etiqueta="Nombre del criterio"
        valor={nombre}
        alCambiar={setNombre}
        placeholder="Por ejemplo: Oncología"
        mostrarAyuda={false}
      />
      <CampoTexto
        etiqueta="Las secciones que contengan"
        valor={patron}
        alCambiar={setPatron}
        placeholder="Por ejemplo: ONCO"
        opcional
        mostrarAyuda={false}
      />
      <div className={estilos.acciones}>
        <Boton
          texto="Agregar criterio"
          deshabilitado={!nombre.trim() || !motivo || ocupado}
          alHacerClic={async () => {
            const creado = await alCrear({
              nombre: nombre.trim(),
              patron_nombre: patron.trim() || null,
            });
            if (creado) {
              setNombre('');
              setPatron('');
            }
          }}
        />
      </div>
    </div>
  );
}

export function PrioridadPage({ propsPantalla }) {
  const criteriosConsulta = useCriterios();
  const serviciosConsulta = useServicios();
  const ordenar = useOrdenarCriterios();
  const editarCriterio = useEditarCriterio();
  const editarSeccion = useEditarSeccion();
  const crearCriterio = useCrearCriterio();
  const claveOrden = useClaveIdempotencia();
  const claveCrear = useClaveIdempotencia();
  const [motivoTexto, setMotivoTexto] = useState('');
  const [resultado, setResultado] = useState(null);
  const motivo = motivoTexto.trim().length >= 3 ? motivoTexto.trim() : '';
  const ocupado =
    ordenar.isPending ||
    editarCriterio.isPending ||
    editarSeccion.isPending ||
    crearCriterio.isPending;
  const estado = useEstadoDeConsulta(criteriosConsulta, {
    estaVacio: () => false,
  });
  const estadoServicios = useEstadoDeConsulta(serviciosConsulta, { estaVacio: () => false });
  const criterios = [...(criteriosConsulta.data?.criterios ?? [])].sort(
    (a, b) => a.orden - b.orden
  );

  const ejecutar = async (accion, mensaje) => {
    try {
      await accion();
      setResultado({ esError: false, mensaje });
      return true;
    } catch (error) {
      setResultado({ esError: true, mensaje: error.message });
      return false;
    }
  };

  const mover = (indice, paso) => {
    const ids = criterios.map((c) => c.id);
    [ids[indice], ids[indice + paso]] = [ids[indice + paso], ids[indice]];
    return ejecutar(async () => {
      try {
        await ordenar.mutateAsync({ cuerpo: { ids, motivo }, claveIdempotencia: claveOrden.clave });
      } finally {
        claveOrden.renovar();
      }
    }, 'Orden guardado');
  };

  const alternar = (criterio) =>
    ejecutar(
      () =>
        editarCriterio.mutateAsync({
          id: criterio.id,
          cuerpo: { activo: !criterio.activo, motivo, version: criterio.version },
        }),
      `${criterio.nombre} quedó ${criterio.activo ? 'inactivo' : 'activo'}`
    );

  const editar = (criterio, datos) =>
    ejecutar(
      () =>
        editarCriterio.mutateAsync({
          id: criterio.id,
          cuerpo: { ...datos, motivo, version: criterio.version },
        }),
      `Criterio ${datos.nombre} actualizado`
    );

  const asignar = (seccion, criterioId) =>
    ejecutar(
      () =>
        editarSeccion.mutateAsync({
          id: seccion.id,
          cuerpo: { criterio_prioridad_id: criterioId, motivo, version: seccion.version },
        }),
      `Sección ${seccion.codigo} actualizada`
    );

  const crear = (datos) =>
    ejecutar(async () => {
      try {
        await crearCriterio.mutateAsync({
          cuerpo: { ...datos, motivo },
          claveIdempotencia: claveCrear.clave,
        });
      } finally {
        claveCrear.renovar();
      }
    }, `${datos.nombre} agregado al final de la lista`);

  return (
    <PantallaProgramacion
      propsPantalla={propsPantalla}
      titulo="Prioridad"
      subtitulo="El criterio más arriba gana cuando un paciente cumple varios"
      migas={[{ texto: 'Configuración', a: '/nutricion/configuracion' }, { texto: 'Prioridad' }]}
    >
      {resultado ? (
        <Aviso
          tipo={resultado.esError ? 'Error' : 'Info'}
          titulo={resultado.esError ? 'No se pudo guardar' : resultado.mensaje}
          detalle={resultado.esError ? resultado.mensaje : undefined}
        />
      ) : null}
      <CampoTexto
        etiqueta="Motivo del cambio"
        valor={motivoTexto}
        alCambiar={setMotivoTexto}
        placeholder="Por ejemplo: indicación de la jefatura de Nutrición"
        ayuda="Queda en la bitácora. Escríbelo antes de mover, activar o asignar."
      />
      <Seccion titulo="Criterios en orden">
        {estado.listo ? (
          <>
            <Criterios
              criterios={criterios}
              motivo={motivo}
              ocupado={ocupado}
              alMover={mover}
              alAlternar={alternar}
              alEditar={editar}
            />
            <NuevoCriterio motivo={motivo} ocupado={ocupado} alCrear={crear} />
          </>
        ) : (
          estado.elemento
        )}
      </Seccion>
      <Seccion titulo="Secciones con prioridad">
        {estadoServicios.listo && estado.listo ? (
          <Secciones
            servicios={serviciosConsulta.data}
            criterios={criterios}
            motivo={motivo}
            ocupado={ocupado}
            alAsignar={asignar}
          />
        ) : estadoServicios.listo ? null : (
          estadoServicios.elemento
        )}
      </Seccion>
    </PantallaProgramacion>
  );
}
