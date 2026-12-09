import { useState } from 'react';
import { useNavigate } from 'react-router';
import {
  AccionEnLinea,
  Aviso,
  Boton,
  CampoTexto,
  Cargando,
  DialogoConfirmacion,
  Seccion,
  TarjetaIndicador,
} from '../../components/ui/index.js';
import { useClaveIdempotencia } from '../../api/ayudas.js';
import { formatearFechaHora } from '../../formato.js';
import {
  hoyLocal,
  useBorrador,
  useProgramacionDelDia,
  usePublicarVersion,
  useRetirarVersion,
} from './api.js';
import { useSesion } from '../../api/sesion.jsx';
import { ListaDelDia } from './DietasDelDiaPage.jsx';
import { TableroHoy } from './TableroHoy.jsx';
import { FiltroFechaFranja } from './FiltroFechaFranja.jsx';
import { PantallaProgramacion } from './PantallaProgramacion.jsx';
import estilos from './Programacion.module.css';

const NOMBRES_CARGA = {
  dinamica_hospitalizacion: 'Lista de hospitalización',
  dinamica_urgencias: 'Lista de urgencias',
};

function Borrador({
  consulta,
  puedePublicar,
  publicadaDefinitiva,
  alPublicar,
  alRetirar,
  ocupado,
}) {
  const [motivo, setMotivo] = useState('');
  if (consulta.isPending) return <Cargando mensaje="Armando el borrador…" />;
  if (consulta.isError) {
    return (
      <Aviso tipo="Error" titulo="No se pudo armar el borrador" detalle={consulta.error.message} />
    );
  }
  const borrador = consulta.data;
  const listas = borrador.cargas;
  const motivoValido = motivo.trim().length >= 3;
  return (
    <Seccion
      titulo={`Borrador · versión ${borrador.numero}`}
      descripcion={
        borrador.corte
          ? `El corte de esta franja es ${formatearFechaHora(borrador.corte)}. Lo que publiques después queda como tardío.`
          : undefined
      }
    >
      <div className={estilos.indicadores}>
        <TarjetaIndicador titulo="Listas para publicar" valor={listas.length} />
        <TarjetaIndicador titulo="Dietas" valor={borrador.dietas} />
        <TarjetaIndicador
          titulo="Pacientes nuevos"
          valor={borrador.cambios.ingresos.length}
          tono={borrador.cambios.ingresos.length ? 'Atencion' : 'Neutro'}
        />
        <TarjetaIndicador
          titulo="Cambios de dieta"
          valor={borrador.cambios.cambios_dieta.length}
          tono={borrador.cambios.cambios_dieta.length ? 'Atencion' : 'Neutro'}
        />
        <TarjetaIndicador titulo="Altas" valor={borrador.cambios.altas.length} />
      </div>
      {borrador.cargas.length ? (
        <ul>
          {borrador.cargas.map((c) => (
            <li key={c.id}>
              {NOMBRES_CARGA[c.tipo] ?? c.tipo} · {c.filas_validas} filas{' '}
              <AccionEnLinea
                texto="Revisar"
                a={`/nutricion/cargas/${c.id}`}
                nombreAccesible={`Revisar ${NOMBRES_CARGA[c.tipo] ?? c.tipo}`}
              />
            </li>
          ))}
        </ul>
      ) : (
        <Aviso
          titulo="Todavía no hay listas"
          detalle="Carga la lista de Dinámica de esta franja y corrige sus observaciones para poder publicar."
        />
      )}
      {puedePublicar ? (
        <div className={estilos.acciones}>
          <Boton
            texto={`Publicar versión ${borrador.numero}`}
            deshabilitado={!listas.length || ocupado}
            notaDeshabilitado={listas.length ? undefined : 'Primero carga la lista de esta franja.'}
            alHacerClic={() => alPublicar(borrador)}
          />
        </div>
      ) : null}
      {puedePublicar && borrador.version_vigente_id && !publicadaDefinitiva ? (
        <div className={estilos.seccion}>
          <CampoTexto
            etiqueta="Motivo para retirar la versión publicada"
            valor={motivo}
            alCambiar={setMotivo}
            ayuda="Cocina y Enfermería dejan de ver esa versión."
          />
          <div className={estilos.acciones}>
            <Boton
              tipo="Alerta"
              texto="Retirar versión publicada"
              deshabilitado={!motivoValido || ocupado}
              alHacerClic={() =>
                alRetirar(borrador.version_vigente_id, motivo.trim(), () => setMotivo(''))
              }
            />
          </div>
        </div>
      ) : null}
    </Seccion>
  );
}

export function ProgramacionPage({ propsPantalla }) {
  const navegar = useNavigate();
  const { puede } = useSesion();
  const [pregunta, setPregunta] = useState(null);
  const [resultado, setResultado] = useState(null);
  const confirmar = (opciones) => new Promise((resolver) => setPregunta({ ...opciones, resolver }));
  const responder = (acepta) => {
    pregunta?.resolver(acepta);
    setPregunta(null);
  };
  const notificar = ({ mensaje, esError = false }) => setResultado({ mensaje, esError });
  const [filtro, setFiltro] = useState({ fecha: hoyLocal(), franjaId: '' });
  const filtros = { fecha: filtro.fecha, franja_id: filtro.franjaId };
  const borrador = useBorrador(filtros);
  const publicado = useProgramacionDelDia(filtros);
  const publicar = usePublicarVersion();
  const retirar = useRetirarVersion();
  const clavePublicar = useClaveIdempotencia();
  const claveRetirar = useClaveIdempotencia();

  const alPublicar = async (datos) => {
    const acepta = await confirmar({
      titulo: `Publicar versión ${datos.numero}`,
      mensaje: `Cocina y Enfermería verán ${datos.dietas} dietas de esta franja. Si ya había una versión publicada, esta la reemplaza.`,
      textoConfirmar: 'Sí, publicar',
    });
    if (!acepta) return;
    try {
      const version = await publicar.mutateAsync({
        versionId: datos.id,
        claveIdempotencia: clavePublicar.clave,
      });
      clavePublicar.renovar();
      notificar({
        mensaje: version.tardia
          ? `Versión ${version.numero} publicada como tardía`
          : `Versión ${version.numero} publicada`,
      });
    } catch (error) {
      clavePublicar.renovar();
      notificar({ esError: true, mensaje: error.message });
    }
  };

  const alRetirar = async (versionId, motivo, limpiar) => {
    const acepta = await confirmar({
      titulo: 'Retirar versión publicada',
      mensaje:
        'La lista publicada de esta franja deja de estar disponible para Cocina y Enfermería.',
      textoConfirmar: 'Sí, retirar',
      tipoConfirmar: 'Alerta',
    });
    if (!acepta) return;
    try {
      await retirar.mutateAsync({
        versionId,
        cuerpo: { motivo },
        claveIdempotencia: claveRetirar.clave,
      });
      claveRetirar.renovar();
      limpiar();
      notificar({ mensaje: 'Versión retirada' });
    } catch (error) {
      claveRetirar.renovar();
      notificar({ esError: true, mensaje: error.message });
    }
  };

  return (
    <PantallaProgramacion
      propsPantalla={propsPantalla}
      titulo={propsPantalla.titulo}
      accionPrimaria={{
        texto: 'Cargar archivos',
        alHacerClic: () => navegar('/nutricion/cargas/nueva'),
      }}
      accionesSecundarias={
        <>
          <AccionEnLinea
            texto="Equivalencias de textos"
            a="/nutricion/configuracion/equivalencias"
          />
          {puede('prioridad.configurar') ? (
            <AccionEnLinea texto="Prioridad" a="/nutricion/configuracion/prioridad" />
          ) : null}
        </>
      }
    >
      <TableroHoy
        alElegir={(fecha, franjaId) => {
          setResultado(null);
          setFiltro({ fecha, franjaId: String(franjaId) });
        }}
      />
      <FiltroFechaFranja
        fecha={filtro.fecha}
        franjaId={filtro.franjaId}
        alCambiar={(valor) => {
          setResultado(null);
          setFiltro(valor);
        }}
      />
      {resultado ? (
        <Aviso
          tipo={resultado.esError ? 'Error' : 'Info'}
          titulo={resultado.esError ? 'No se pudo completar' : resultado.mensaje}
          detalle={resultado.esError ? resultado.mensaje : undefined}
        />
      ) : null}
      {filtro.franjaId ? (
        <>
          <Borrador
            consulta={borrador}
            puedePublicar={puede('programacion.publicar')}
            publicadaDefinitiva={Boolean(publicado.data?.definitiva)}
            alPublicar={alPublicar}
            alRetirar={alRetirar}
            ocupado={publicar.isPending || retirar.isPending}
          />
          <Seccion titulo="Lo que está publicado">
            {publicado.data?.version ? (
              <AccionEnLinea
                texto="Ver versión"
                a={`/nutricion/programacion/versiones/${publicado.data.version.id}`}
              />
            ) : null}
            <ListaDelDia consulta={publicado} rolBase={propsPantalla.rolBase} />
          </Seccion>
        </>
      ) : (
        <Aviso
          titulo="Elige una franja"
          detalle="Escoge la fecha y la comida que vas a programar."
        />
      )}
      <DialogoConfirmacion
        abierto={Boolean(pregunta)}
        titulo={pregunta?.titulo ?? ''}
        mensaje={pregunta?.mensaje ?? ''}
        textoConfirmar={pregunta?.textoConfirmar ?? 'Sí, confirmar'}
        textoCancelar="Cancelar"
        tipoConfirmar={pregunta?.tipoConfirmar ?? 'Primario'}
        alConfirmar={() => responder(true)}
        alCancelar={() => responder(false)}
      />
    </PantallaProgramacion>
  );
}
