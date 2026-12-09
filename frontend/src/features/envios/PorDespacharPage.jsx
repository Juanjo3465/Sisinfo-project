import { useEffect, useMemo, useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { Pantalla } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  Seccion,
  Selector,
  useDialogos,
  useEstadoDeConsulta,
  useNotificaciones,
} from '../../components/ui/index.js';
import { formatearHora } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import { useFranjas } from '../parametros/index.js';
import {
  claveIdempotenciaAleatoria,
  hoyBogota,
  useConfirmarEnvio,
  useMarcarEntrega,
  useMarcarVistaVersion,
  useProgramacionPorDespachar,
} from './api.js';
import { claveElemento, pendientesDeDieta, seccionesDeLaLista } from './despacho.js';
import { TablaSeccion } from './TablaSeccion.jsx';
import estilos from './Envios.module.css';

const TITULO = 'Por despachar';

/**
 * «Por despachar» del contratista [guía P5 T4]: la programación de una franja por piso y
 * sección, en orden de prioridad. Confirma por sección o elemento a elemento (solo con la
 * versión definitiva) y marca no elaborada o no entregada con justificación.
 */
export function PorDespacharPage({ propsPantalla }) {
  const { sesion, rolBase, menu, rutaActual, alSalir, tema, alCambiarTema } = propsPantalla;
  const { confirmar } = useDialogos();
  const { notificar } = useNotificaciones();
  const [fecha] = useState(() => hoyBogota());
  const franjas = useFranjas(fecha);
  const [franjaId, setFranjaId] = useState('');
  const franjaActiva = franjaId || String(franjas.data?.elementos?.[0]?.id ?? '');
  const programa = useProgramacionPorDespachar({ fecha, franja_id: franjaActiva });
  const estado = useEstadoDeConsulta(programa, {
    estaVacio: (d) => !d?.servicios?.length,
    tituloVacio: 'Sin programación para esta franja',
    detalleVacio: 'Cuando Nutrición publique la lista de la franja, aparecerá aquí.',
  });

  const enviar = useConfirmarEnvio();
  const marcar = useMarcarEntrega();
  const vista = useMarcarVistaVersion();
  const [seleccion, setSeleccion] = useState(() => new Set());
  const [marca, setMarca] = useState(null);
  const [justificacion, setJustificacion] = useState('');
  const [errorMarca, setErrorMarca] = useState('');

  // La cocina «ve» la versión una vez por versión (M-P5-2, D3). La marca queda en la caché
  // de consultas de la aplicación: sobrevive a remontajes sin usar almacenamiento del navegador.
  const qc = useQueryClient();
  useEffect(() => {
    const version = programa.data?.version;
    if (!version || version.vista_por_cocina_en) return;
    const clave = ['envios', 'vista-cocina', version.id];
    if (qc.getQueryData(clave)) return;
    qc.setQueryData(clave, true);
    vista.mutate({
      versionId: version.id,
      claveIdempotencia: claveIdempotenciaAleatoria('vista'),
    });
    // vista es estable para este efecto; solo nos importa la versión que llega.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [programa.data]);

  const definitiva = Boolean(programa.data?.definitiva);
  const secciones = useMemo(() => seccionesDeLaLista(programa.data), [programa.data]);
  const ocupado = enviar.isPending || marcar.isPending;

  const alternar = (clase, id) => {
    const clave = claveElemento(clase, id);
    setSeleccion((previa) => {
      const siguiente = new Set(previa);
      if (siguiente.has(clave)) siguiente.delete(clave);
      else siguiente.add(clave);
      return siguiente;
    });
  };

  const confirmarSeccion = async (seccion) => {
    const n = seccion.dietas.flatMap(pendientesDeDieta).length;
    const ok = await confirmar({
      titulo: `Confirmar envío de ${seccion.nombre}`,
      mensaje: `Se confirmarán ${n} elementos pendientes de esta sección. El envío queda registrado con tu nombre y la hora.`,
      textoConfirmar: 'Confirmar envío',
    });
    if (!ok) return;
    enviar.mutate(
      {
        cuerpo: { modo: 'seccion', fecha, franja_id: Number(franjaActiva), seccion_id: seccion.id },
        claveIdempotencia: claveIdempotenciaAleatoria('envio'),
      },
      { onSuccess: () => notificar({ tipo: 'exito', texto: 'Envío confirmado.' }) }
    );
  };

  const confirmarSeleccion = async () => {
    const elementos = [...seleccion].map((clave) => {
      const [clase, id] = clave.split(':');
      return { clase, id: Number(id) };
    });
    const ok = await confirmar({
      titulo: 'Confirmar envío de los elementos marcados',
      mensaje: `Se confirmarán ${elementos.length} elementos.`,
      textoConfirmar: 'Confirmar envío',
    });
    if (!ok) return;
    enviar.mutate(
      {
        cuerpo: { modo: 'individual', fecha, franja_id: Number(franjaActiva), elementos },
        claveIdempotencia: claveIdempotenciaAleatoria('envio'),
      },
      {
        onSuccess: () => {
          setSeleccion(new Set());
          notificar({ tipo: 'exito', texto: 'Envío confirmado.' });
        },
      }
    );
  };

  const guardarMarca = () => {
    if (!justificacion.trim()) {
      setErrorMarca('Escribe la justificación.');
      return;
    }
    setErrorMarca('');
    marcar.mutate(
      {
        cuerpo: { ...marca.cuerpo, justificacion: justificacion.trim() },
        claveIdempotencia: claveIdempotenciaAleatoria('marca'),
      },
      {
        onSuccess: () => {
          setMarca(null);
          setJustificacion('');
          notificar({ tipo: 'exito', texto: 'Marca registrada.' });
        },
      }
    );
  };

  const elegirMarca = (cuerpo, etiqueta) => setMarca({ cuerpo, etiqueta });

  const errorEnvio = enviar.error?.message ?? marcar.error?.message;
  const nSeleccion = seleccion.size;

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual ?? `/${rolBase}/despacho`}
      horario="Visible"
      titulo={TITULO}
      migas={[{ texto: 'Inicio', a: menu?.inicio ?? '/' }, { texto: TITULO }]}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      <div className={estilos.filtros}>
        <Selector
          etiqueta="Franja"
          valor={franjaActiva}
          alCambiar={(v) => {
            setFranjaId(v);
            setSeleccion(new Set());
          }}
          opciones={(franjas.data?.elementos ?? []).map((f) => ({
            valor: String(f.id),
            etiqueta: f.nombre,
          }))}
          nombre="franja"
        />
        <Boton
          tipo="Secundario"
          texto={`Confirmar selección (${nSeleccion})`}
          deshabilitado={ocupado || !definitiva || nSeleccion === 0}
          alHacerClic={confirmarSeleccion}
        />
      </div>

      {errorEnvio ? (
        <Aviso tipo="Error" titulo="No se pudo completar la acción" detalle={errorEnvio} />
      ) : null}

      {programa.data && !definitiva ? (
        <Aviso
          tipo="Atencion"
          titulo="La lista todavía no es definitiva"
          detalle={`Las dietas se pueden enviar desde el corte, a las ${formatearHora(programa.data.corte)}. Las peticiones extra sí se pueden enviar ahora.`}
        />
      ) : null}

      {!estado.listo
        ? estado.elemento
        : secciones.map((seccion) => (
            <Seccion
              key={seccion.id}
              titulo={`${seccion.servicio} · ${seccion.codigo} ${seccion.nombre}`}
            >
              <TablaSeccion
                dietas={seccion.dietas}
                seleccion={seleccion}
                alAlternar={alternar}
                alMarcar={elegirMarca}
                deshabilitado={ocupado || !definitiva}
                alConfirmarSeccion={() => confirmarSeccion(seccion)}
              />
            </Seccion>
          ))}

      {marca ? (
        <Seccion titulo={`Marcar ${marca.etiqueta}`}>
          <CampoTexto
            etiqueta="Justificación"
            valor={justificacion}
            alCambiar={setJustificacion}
            mensajeError={errorMarca}
            nombre="justificacion"
          />
          <div className={estilos.accionesFiltros}>
            <Boton tipo="Secundario" texto="Cancelar" alHacerClic={() => setMarca(null)} />
            <Boton texto="Guardar marca" deshabilitado={ocupado} alHacerClic={guardarMarca} />
          </div>
        </Seccion>
      ) : null}
    </Pantalla>
  );
}
