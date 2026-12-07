import { useState } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router';
import { Pantalla } from '../../components/layout/index.js';
import { Aviso, Seccion } from '../../components/ui/index.js';
import { FormularioCarga, PanelRevisarCarga } from '../cargas/index.js';
import { Campana } from '../inicio/index.js';
import { deducirMesDesdeNombreArchivo } from './mesArchivo.js';

export function CargarExcelConveniosPage({
  sesion,
  rolBase,
  menu,
  alSalir,
  tema,
  alCambiarTema,
}) {
  const navegar = useNavigate();
  const qc = useQueryClient();
  const [cargaValidada, setCargaValidada] = useState(null);

  const aTerminar = Number(cargaValidada?.resumen?.a_terminar ?? 0);
  const esReemplazar = cargaValidada?.campos?.modo === 'reemplazar';

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual="/docencia/convenios"
      horario="NoAplica"
      migas={[
        { texto: 'Convenios del mes', a: '/docencia/convenios' },
        { texto: 'Cargar Excel de convenios' },
      ]}
      titulo="Cargar Excel de convenios"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
      slotCampana={<Campana rolBase={rolBase} />}
    >
      {!cargaValidada ? (
        <Seccion titulo="Subir archivo de Docencia (.xlsx)">
          <FormularioCarga
            tipo="convenios"
            deducirMes={deducirMesDesdeNombreArchivo}
            alTerminar={(carga) => setCargaValidada(carga)}
            alCancelar={() => navegar('/docencia/convenios')}
          />
        </Seccion>
      ) : (
        <>
          {esReemplazar && aTerminar > 0 ? (
            <Aviso
              tipo="Atencion"
              titulo="Modo reemplazar: convenios vigentes que se terminarán"
              detalle={`Al aplicar esta carga, ${aTerminar} convenio(s) vigente(s) del mes que no aparecen en el archivo pasarán a estado terminado.`}
            />
          ) : null}
          <PanelRevisarCarga
            cargaId={cargaValidada.id}
            puedeOperar
            alAplicada={async () => {
              await Promise.all([
                qc.invalidateQueries({ queryKey: ['convenios'] }),
                qc.invalidateQueries({ queryKey: ['servicios-medicos'] }),
              ]);
              navegar('/docencia/convenios');
            }}
          />
        </>
      )}
    </Pantalla>
  );
}
