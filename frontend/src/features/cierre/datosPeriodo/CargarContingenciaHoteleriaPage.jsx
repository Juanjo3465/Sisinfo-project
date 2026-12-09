import { useState } from 'react';
import { useNavigate } from 'react-router';
import { useSesion } from '../../../api/sesion.jsx';
import { Pantalla } from '../../../components/layout/index.js';
import { Aviso, Seccion } from '../../../components/ui/index.js';
import { FormularioCarga, PanelRevisarCarga, useFranjas } from '../../cargas/index.js';
import { Campana } from '../../inicio/index.js';
import { usePeriodoDeFecha } from './api.js';
import { ESTADOS_PERIODO, SUBTIPOS_HOTELERIA, descripcionPeriodo } from './textos.js';

const DESTINO = '/hoteleria/archivos';
const PERMISO = 'cargas.contingencia_hoteleria';

function subtituloDe(fecha, consulta) {
  if (!fecha) return 'Elige la fecha del servicio para ver a qué periodo pertenece.';
  if (consulta.isPending) return 'Buscando el periodo de la fecha…';
  if (consulta.isError) return 'No se pudo consultar el periodo de la fecha.';
  if (!consulta.data) return 'La fecha no pertenece a ningún periodo.';
  return `Periodo ${descripcionPeriodo(consulta.data)}`;
}

function AvisoPeriodo({ fecha, consulta }) {
  if (!fecha || consulta.isPending || consulta.isError) return null;
  const periodo = consulta.data;
  if (!periodo) {
    return (
      <Aviso
        tipo="Error"
        titulo="Fecha fuera de los periodos"
        detalle="No hay un periodo para esa fecha: las filas quedarán fuera del periodo."
      />
    );
  }
  if (periodo.estado === 'en_revision') {
    return (
      <Aviso
        tipo="Atencion"
        titulo="Carga tardía"
        detalle={`El periodo ${periodo.nombre} está en revisión: esta carga se incluirá como dato tardío.`}
      />
    );
  }
  if (periodo.estado === 'cerrando' || periodo.estado === 'aprobado') {
    return (
      <Aviso
        tipo="Error"
        titulo={`Periodo ${ESTADOS_PERIODO[periodo.estado].toLowerCase()}`}
        detalle={`El periodo ${periodo.nombre} ya no recibe datos: las filas quedarán fuera del periodo.`}
      />
    );
  }
  return null;
}

export function CargarContingenciaHoteleriaPage({ propsPantalla }) {
  const navegar = useNavigate();
  const { puede } = useSesion();
  const franjas = useFranjas();
  const [fecha, setFecha] = useState('');
  const [carga, setCarga] = useState(null);
  const periodo = usePeriodoDeFecha(fecha || null);

  return (
    <Pantalla
      {...propsPantalla}
      slotCampana={<Campana rolBase={propsPantalla.rolBase} />}
      horario="NoAplica"
      destinoVolver={DESTINO}
      titulo="Cargar formato de contingencia"
      subtitulo={subtituloDe(fecha, periodo)}
    >
      {franjas.isError ? (
        <Aviso
          tipo="Error"
          titulo="No se pudieron cargar las franjas"
          detalle="Intenta recargar la página o revisa la conexión."
        />
      ) : null}
      {carga ? null : <AvisoPeriodo fecha={fecha} consulta={periodo} />}
      <FormularioCarga
        tipo="contingencia"
        franjas={franjas.data ?? []}
        subtipos={SUBTIPOS_HOTELERIA}
        alCambiarCampo={(campo, valor) => {
          if (campo === 'fecha_servicio') setFecha(valor);
        }}
        alTerminar={setCarga}
        alCancelar={() => navegar(DESTINO)}
      />
      {carga ? (
        <Seccion titulo="Resultado de validación">
          <PanelRevisarCarga
            cargaId={carga.id}
            puedeOperar={puede(PERMISO)}
            alAplicada={() => navegar(DESTINO)}
          />
        </Seccion>
      ) : null}
    </Pantalla>
  );
}
