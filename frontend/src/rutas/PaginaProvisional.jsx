import { Aviso } from '../components/ui/Aviso/Aviso.jsx';
import { Pantalla } from '../components/layout/Pantalla/Pantalla.jsx';

export function PaginaProvisional({
  sesion,
  rolBase,
  menu,
  rutaActual,
  titulo,
  paquete,
  horario = 'NoAplica',
  tema,
  alCambiarTema,
}) {
  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual}
      horario={horario}
      titulo={titulo}
      subtitulo={`Esta pantalla la construye ${paquete}`}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <Aviso
        tipo="Info"
        titulo="Pantalla provisional"
        detalle={`Esta vista será reemplazada por el módulo del paquete ${paquete}.`}
      />
    </Pantalla>
  );
}
