import { useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import {
  AccionEnLinea,
  Aviso,
  Boton,
  CampoTexto,
  DialogoConfirmacion,
  ParesClaveValor,
  Seccion,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { useClaveIdempotencia } from '../../api/ayudas.js';
import { useSesion } from '../../api/sesion.jsx';
import { formatearFechaCorta, formatearFechaHora } from '../../formato.js';
import { useCancelarDieta, useDieta, useFranjasPacientes } from './api.js';
import { accionesDieta } from './extensiones.js';
import { PantallaProgramacion } from './PantallaProgramacion.jsx';
import { CAMBIOS, ESTADOS_DIETA, ESTADOS_VERSION, RUTAS_FICHA, filaDieta } from './textos.js';
import estilos from './Programacion.module.css';

function DialogoCancelar({ abierto, alConfirmar, alCancelar }) {
  const [motivo, setMotivo] = useState('');
  const [intentado, setIntentado] = useState(false);
  const valido = motivo.trim().length >= 3;
  return (
    <DialogoConfirmacion
      abierto={abierto}
      titulo="Cancelar dieta"
      mensaje="La dieta y sus adicionales quedan cancelados. Las peticiones extra del paciente siguen en pie."
      textoConfirmar="Sí, cancelar dieta"
      textoCancelar="No, volver"
      tipoConfirmar="Alerta"
      alConfirmar={() => {
        if (!valido) {
          setIntentado(true);
          return;
        }
        alConfirmar(motivo.trim());
      }}
      alCancelar={alCancelar}
    >
      <CampoTexto
        etiqueta="Motivo"
        valor={motivo}
        alCambiar={setMotivo}
        mensajeError={
          (motivo || intentado) && !valido ? 'Escribe al menos 3 caracteres.' : undefined
        }
        ayuda="Por ejemplo: paciente en ayuno para cirugía."
      />
    </DialogoConfirmacion>
  );
}

function Contenido({ consulta, rolBase, puedeCancelar, alCancelar }) {
  const franjas = useFranjasPacientes(consulta.data?.fecha);
  const estado = useEstadoDeConsulta(consulta, {
    tituloNoEncontrado: 'Dieta no encontrada',
    detalleNoEncontrado: 'La dieta no existe o ya no está disponible.',
  });
  if (!estado.listo) return estado.elemento;
  const dieta = consulta.data;
  const fila = filaDieta(dieta);
  const franja = (franjas.data ?? []).find((f) => f.id === dieta.franja_id);
  const rutaFicha = RUTAS_FICHA[rolBase];
  const cancelable =
    puedeCancelar && dieta.estado === 'programada' && dieta.version?.estado === 'vigente';
  const Acciones = accionesDieta();
  return (
    <>
      <Seccion titulo="Paciente">
        <ParesClaveValor
          pares={[
            { clave: 'Nombre', valor: dieta.paciente.nombre },
            { clave: 'Historia clínica', valor: dieta.paciente.historia_clinica },
            { clave: 'Piso', valor: dieta.servicio.piso },
            { clave: 'Sección', valor: `${dieta.seccion.codigo} · ${dieta.seccion.nombre}` },
            { clave: 'Cama', valor: fila.cama },
          ]}
        />
        {rutaFicha ? (
          <AccionEnLinea texto="Ver ficha del paciente" a={`${rutaFicha}/${dieta.paciente.id}`} />
        ) : null}
      </Seccion>
      <Seccion titulo="Dieta">
        <ParesClaveValor
          pares={[
            { clave: 'Fecha', valor: formatearFechaCorta(dieta.fecha) },
            { clave: 'Franja', valor: franja?.nombre ?? `Franja ${dieta.franja_id}` },
            { clave: 'Dieta', valor: fila.dieta },
            ...(dieta.dieta_anterior
              ? [{ clave: 'Dieta anterior', valor: dieta.dieta_anterior.nombre }]
              : []),
            { clave: 'Cambio', valor: CAMBIOS[dieta.cambio] || 'Sin cambios' },
            { clave: 'Prioridad', valor: fila.prioridad || 'Sin prioridad' },
            { clave: 'Adicionales', valor: fila.adicionales || 'Ninguno' },
            { clave: 'Estado', valor: ESTADOS_DIETA[dieta.estado] ?? dieta.estado },
            ...(dieta.version
              ? [
                  {
                    clave: 'Versión',
                    valor: `${dieta.version.numero} · ${ESTADOS_VERSION[dieta.version.estado] ?? dieta.version.estado}`,
                  },
                ]
              : []),
          ]}
        />
      </Seccion>
      {'restricciones' in dieta ? (
        <Seccion titulo="Indicaciones clínicas">
          <ParesClaveValor
            pares={[
              { clave: 'Texto de la orden', valor: dieta.dieta_texto || '—' },
              { clave: 'Observaciones', valor: dieta.observaciones || '—' },
              { clave: 'Restricciones', valor: dieta.restricciones || '—' },
              { clave: 'Área', valor: dieta.area_servicio || '—' },
              {
                clave: 'Ordenada',
                valor: dieta.ordenada_en ? formatearFechaHora(dieta.ordenada_en) : '—',
              },
            ]}
          />
        </Seccion>
      ) : null}
      {dieta.envio || dieta.envio_id != null ? (
        <Seccion titulo="Envío">
          <ParesClaveValor
            pares={[
              { clave: 'Envío', valor: `#${dieta.envio?.id ?? dieta.envio_id}` },
              ...(dieta.envio?.estado ? [{ clave: 'Estado', valor: dieta.envio.estado }] : []),
            ]}
          />
        </Seccion>
      ) : null}
      {dieta.peticiones?.length ? (
        <Seccion titulo="Peticiones extra">
          <Tabla
            columnas={[
              { clave: 'producto', titulo: 'Producto' },
              { clave: 'franja', titulo: 'Franja' },
              { clave: 'estado', titulo: 'Estado' },
            ]}
            filas={dieta.peticiones.map((p, indice) => ({
              id: p.id ?? indice,
              producto:
                (p.producto ?? '—') + (p.cantidad && p.cantidad > 1 ? ` ×${p.cantidad}` : ''),
              franja: p.franja ?? '—',
              estado: p.estado ?? '—',
            }))}
            mapearAMovil={(p) => ({
              titulo: p.producto,
              detalle: p.franja,
              valor: p.estado,
            })}
          />
        </Seccion>
      ) : null}
      {dieta.cancelacion ? (
        <Aviso
          tipo="Atencion"
          titulo="Dieta cancelada"
          detalle={`${dieta.cancelacion.motivo ?? ''} · ${formatearFechaHora(dieta.cancelacion.en)}`}
        />
      ) : null}
      <div className={estilos.acciones}>
        {cancelable ? (
          <Boton tipo="Alerta" texto="Cancelar dieta" alHacerClic={alCancelar} />
        ) : null}
        {Acciones.map((Accion, indice) => (
          <Accion key={indice} dieta={dieta} rolBase={rolBase} />
        ))}
      </div>
    </>
  );
}

export function DetalleDieta({ dietaId, rolBase }) {
  const { puede } = useSesion();
  const consulta = useDieta(dietaId);
  const cancelar = useCancelarDieta();
  const clave = useClaveIdempotencia();
  const [dialogo, setDialogo] = useState(false);
  const [resultado, setResultado] = useState(null);

  const confirmarCancelacion = async (motivo) => {
    setDialogo(false);
    try {
      await cancelar.mutateAsync({ dietaId, motivo, claveIdempotencia: clave.clave });
      clave.renovar();
      setResultado({ esError: false, mensaje: 'Dieta cancelada' });
    } catch (error) {
      clave.renovar();
      setResultado({ esError: true, mensaje: error.message });
    }
  };

  return (
    <>
      {resultado ? (
        <Aviso
          tipo={resultado.esError ? 'Error' : 'Info'}
          titulo={resultado.esError ? 'No se pudo cancelar' : resultado.mensaje}
          detalle={resultado.esError ? resultado.mensaje : undefined}
        />
      ) : null}
      <Contenido
        consulta={consulta}
        rolBase={rolBase}
        puedeCancelar={puede('dietas.cancelar')}
        alCancelar={() => setDialogo(true)}
      />
      {dialogo ? (
        <DialogoCancelar
          abierto
          alConfirmar={confirmarCancelacion}
          alCancelar={() => setDialogo(false)}
        />
      ) : null}
    </>
  );
}

export function DetalleDietaPage({ propsPantalla }) {
  const { id } = useParams();
  const navegar = useNavigate();
  return (
    <PantallaProgramacion
      propsPantalla={propsPantalla}
      titulo="Detalle de la dieta"
      alVolver={() => navegar(-1)}
    >
      <DetalleDieta dietaId={id} rolBase={propsPantalla.rolBase} />
    </PantallaProgramacion>
  );
}
