import { useParams, useSearchParams } from 'react-router';
import { Pantalla } from '../../../components/layout/index.js';
import {
  Chip,
  GrupoChipsFiltro,
  Seccion,
  useEstadoDeConsulta,
} from '../../../components/ui/index.js';
import { ConsultaComidasMedicos, ConsultaMarcaciones } from '../../consumos_medicos/index.js';
import { ConsultaEnvios } from '../../envios/index.js';
import { Campana } from '../../inicio/index.js';
import { ConsultaPeticiones } from '../../peticiones/index.js';
import { ConsultaDietas } from '../../programacion/index.js';
import { hoyBogotaIso, usePeriodo, usePeriodoDeFecha } from './api.js';
import { FUENTES, descripcionPeriodo, rutaRegistros } from './textos.js';
import estilos from './DatosPeriodo.module.css';

function ContenidoPestana({ periodo, fuente }) {
  const base = rutaRegistros(periodo.id);
  // Las 5 consultas son las de sus módulos dueños [PLAN «Trabajo repetido»], fijadas al
  // periodo con `rango` y enlazadas a la Trazabilidad de cada registro.
  const rango = { desde: periodo.desde, hasta: periodo.hasta };
  if (fuente === 'programacion') {
    return (
      <Seccion titulo="Programación de dietas">
        <ConsultaDietas
          rolBase="hoteleria"
          rango={rango}
          rutaDetalle={(id) => `${base}/programacion/${id}`}
        />
      </Seccion>
    );
  }
  if (fuente === 'marcaciones') {
    return (
      <ConsultaMarcaciones
        rango={rango}
        rutaDetalle={(id) => `${base}/marcaciones/${id}`}
        tituloSeccion="Marcaciones del biométrico"
      />
    );
  }
  if (fuente === 'comidas') {
    return (
      <ConsultaComidasMedicos
        rango={rango}
        clavePreferencias={null}
        rutaDetalleBase={`${base}/comidas`}
        mostrarAccionNueva={false}
        tituloSeccion="Comidas de médicos"
      />
    );
  }
  if (fuente === 'peticiones') {
    return (
      <Seccion titulo="Peticiones extra">
        <ConsultaPeticiones
          vistaId="hoteleria-datos-periodo-peticiones"
          modo="rango"
          rango={rango}
          rutaDetalle={(id) => `${base}/peticiones/${id}`}
        />
      </Seccion>
    );
  }
  return (
    <Seccion titulo="Envíos del contratista">
      <ConsultaEnvios rango={rango} rutaDetalle={(id) => `${base}/envios/${id}`} />
    </Seccion>
  );
}

export function DatosDelPeriodoPage({ propsPantalla }) {
  const { id } = useParams();
  const [parametros, setParametros] = useSearchParams();
  const porFecha = usePeriodoDeFecha(id ? null : hoyBogotaIso());
  const porId = usePeriodo(id);
  const consulta = id ? porId : porFecha;
  const estado = useEstadoDeConsulta(consulta, {
    estaVacio: (periodo) => !periodo,
    tituloVacio: id ? 'Periodo no encontrado' : 'No hay un periodo para hoy',
    detalleVacio: id
      ? 'El periodo no existe o ya no está disponible.'
      : 'Abre el periodo del mes en Periodos de liquidación para ver sus datos.',
  });
  const periodo = estado.listo ? consulta.data : null;
  const fuente = FUENTES.some((f) => f.id === parametros.get('fuente'))
    ? parametros.get('fuente')
    : 'programacion';
  const migas = id
    ? [
        { texto: 'Periodos de liquidación', a: '/hoteleria/periodos' },
        { texto: periodo?.nombre ?? 'Periodo' },
        { texto: 'Datos del periodo' },
      ]
    : [{ texto: 'Periodo actual', a: '/hoteleria/periodo' }, { texto: 'Datos del periodo' }];

  return (
    <Pantalla
      {...propsPantalla}
      slotCampana={<Campana rolBase={propsPantalla.rolBase} />}
      horario="NoAplica"
      migas={migas}
      titulo="Datos del periodo"
      subtitulo={descripcionPeriodo(periodo)}
    >
      {!periodo ? (
        estado.elemento
      ) : (
        <>
          <GrupoChipsFiltro etiqueta="Fuente de los datos" className={estilos.pestanas}>
            {FUENTES.map((f) => (
              <Chip
                key={f.id}
                texto={f.texto}
                esRadio
                seleccionado={fuente === f.id}
                alHacerClic={() => setParametros({ fuente: f.id }, { replace: true })}
              />
            ))}
          </GrupoChipsFiltro>
          <ContenidoPestana key={`${periodo.id}-${fuente}`} periodo={periodo} fuente={fuente} />
        </>
      )}
    </Pantalla>
  );
}
