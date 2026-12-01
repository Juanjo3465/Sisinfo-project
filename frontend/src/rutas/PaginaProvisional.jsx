import { Aviso } from '../components/ui/Aviso/Aviso.jsx';
import { Pantalla } from '../components/layout/Pantalla/Pantalla.jsx';
import { Campana, PanelDeInicio } from '../features/inicio/index.js';

export function PaginaProvisional({
  sesion,
  rolBase,
  menu,
  rutaActual,
  titulo,
  paquete,
  horario = 'NoAplica',
  alSalir,
  tema,
  alCambiarTema,
}) {
  const esInicioRol = rutaActual === menu?.inicio;

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual}
      horario={horario}
      titulo={titulo}
      subtitulo={`Esta pantalla la construye ${paquete}`}
      slotCampana={<Campana rolBase={rolBase} />}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      {esInicioRol ? <PanelDeInicio /> : null}
      <Aviso
        tipo="Info"
        titulo="Pantalla provisional"
        detalle={`Esta vista será reemplazada por el módulo del paquete ${paquete}.`}
      />
    </Pantalla>
  );
}
