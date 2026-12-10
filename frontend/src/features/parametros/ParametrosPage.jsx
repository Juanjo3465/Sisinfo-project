// Parámetros del contrato (P2, T7/T8): una pantalla con cuatro pestañas (Dietas y
// menús, Franjas, Impuestos, Contrato) [API 6], [Figma · Hotelería · Parámetros].
import { useState } from 'react';
import { useNavigate } from 'react-router';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import { Boton, Chip, GrupoChipsFiltro } from '../../components/ui/index.js';
import { formatearFechaLarga } from '../../formato.js';
import { Campana } from '../inicio/index.js';
import { useContrato } from './api.js';
import { DietasMenusTab } from './DietasMenusTab.jsx';
import { FranjasTab } from './FranjasTab.jsx';
import { ContratoTab, ImpuestosTab } from './ImpuestosContratoTab.jsx';
import estilos from './Parametros.module.css';

const PESTANAS = [
  { id: 'dietas', texto: 'Dietas y menús' },
  { id: 'franjas', texto: 'Franjas' },
  { id: 'impuestos', texto: 'Impuestos' },
  { id: 'contrato', texto: 'Contrato' },
];

export function ParametrosPage({
  sesion,
  rolBase,
  menu,
  rutaActual = '/hoteleria/parametros',
  alSalir,
  tema,
  alCambiarTema,
}) {
  const navegar = useNavigate();
  const { puede } = useSesion();
  const puedeEditar = puede('parametros.editar');
  const [pestana, setPestana] = useState('dietas');
  const contrato = useContrato();
  const subtitulo = contrato.data
    ? `${contrato.data.nombre} · vigente del ${formatearFechaLarga(contrato.data.vigente_desde)} al ${formatearFechaLarga(contrato.data.vigente_hasta)}.`
    : undefined;

  const accionPrimaria = puedeEditar
    ? {
        texto: 'Nueva dieta o menú',
        alHacerClic: () => navegar('/hoteleria/parametros/menu/nuevo'),
      }
    : undefined;
  const accionesSecundarias = puedeEditar ? (
    <Boton
      tipo="Secundario"
      texto="Incremento de precios"
      alHacerClic={() => navegar('/hoteleria/parametros/incremento')}
    />
  ) : undefined;

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      slotCampana={<Campana rolBase={rolBase} />}
      rutaActual={rutaActual}
      horario="NoAplica"
      titulo="Parámetros del contrato"
      subtitulo={subtitulo}
      accionPrimaria={accionPrimaria}
      accionesSecundarias={accionesSecundarias}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <GrupoChipsFiltro etiqueta="Secciones de parámetros" className={estilos.pestanas}>
        {PESTANAS.map((p) => (
          <Chip
            key={p.id}
            texto={p.texto}
            esRadio
            seleccionado={pestana === p.id}
            alHacerClic={() => setPestana(p.id)}
          />
        ))}
      </GrupoChipsFiltro>

      {pestana === 'dietas' ? <DietasMenusTab puedeEditar={puedeEditar} /> : null}
      {pestana === 'franjas' ? <FranjasTab puedeEditar={puedeEditar} /> : null}
      {pestana === 'impuestos' ? <ImpuestosTab puedeEditar={puedeEditar} /> : null}
      {pestana === 'contrato' ? (
        <ContratoTab
          puedeEditar={puedeEditar}
          alNuevoContrato={() => navegar('/hoteleria/parametros/contrato/nuevo')}
        />
      ) : null}
    </Pantalla>
  );
}
