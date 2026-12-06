import { useState } from 'react';
import { useNavigate } from 'react-router';
import { Aviso, Chip, GrupoChipsFiltro } from '../../components/ui/index.js';
import { useFranjas } from './api.js';
import { FormularioCarga } from './FormularioCarga.jsx';
import { PantallaCargas } from './PantallaCargas.jsx';
import { HISTORIAL_POR_ROL, TIPOS_CARGA } from './tipos.js';

const TIPOS_DE_NUTRICION = HISTORIAL_POR_ROL.nutricion.tipos;

/** Nutrición sube listas de Dinámica y censos; al validar lleva a Revisar carga. */
export function CargarArchivosPage({ propsPantalla }) {
  const navegar = useNavigate();
  const [tipo, setTipo] = useState(TIPOS_DE_NUTRICION[0]);
  const franjas = useFranjas();
  const inicio = propsPantalla.menu?.inicio ?? '/';
  const requiereFranja = TIPOS_CARGA[tipo]?.campos?.includes('franja_id');

  return (
    <PantallaCargas propsPantalla={propsPantalla} titulo="Cargar archivos" destinoVolver={inicio}>
      <GrupoChipsFiltro etiqueta="Qué vas a cargar">
        {TIPOS_DE_NUTRICION.map((t) => (
          <Chip
            key={t}
            esRadio
            texto={TIPOS_CARGA[t].etiqueta}
            seleccionado={tipo === t}
            alHacerClic={() => setTipo(t)}
          />
        ))}
      </GrupoChipsFiltro>
      {franjas.isError && requiereFranja ? (
        <Aviso
          tipo="Error"
          titulo="No se pudieron cargar las franjas"
          detalle="Intenta recargar la página o revisa la conexión."
        />
      ) : null}
      <FormularioCarga
        key={tipo}
        tipo={tipo}
        franjas={franjas.data ?? []}
        alTerminar={(carga) => navegar(`${HISTORIAL_POR_ROL.nutricion.rutaRevision}/${carga.id}`)}
        alCancelar={() => navegar(inicio)}
      />
    </PantallaCargas>
  );
}
