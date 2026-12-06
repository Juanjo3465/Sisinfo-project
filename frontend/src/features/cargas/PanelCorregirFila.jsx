import { useState } from 'react';
import {
  Boton,
  CampoTexto,
  Chip,
  GrupoChipsFiltro,
  PanelDeslizante,
  ParesClaveValor,
} from '../../components/ui/index.js';
import { TIPOS_CON_EQUIVALENCIA, TIPOS_OBSERVACION, TIPOS_SOLO_ACEPTAR } from './tipos.js';
import estilos from './PanelRevisarCarga.module.css';

function PanelCorregirFilaContenido({ observacion, guardando, errores, alGuardar }) {
  const soloAceptar = TIPOS_SOLO_ACEPTAR.includes(observacion.tipo);
  const conEquivalencia = TIPOS_CON_EQUIVALENCIA.includes(observacion.tipo);
  const [accion, setAccion] = useState(soloAceptar ? 'aceptar' : 'corregir');
  const [correccion, setCorreccion] = useState(observacion.sugerencia ?? '');
  const [nota, setNota] = useState('');
  const [guardarEquivalencia, setGuardarEquivalencia] = useState(false);
  const [erroresLocales, setErroresLocales] = useState({});

  const guardar = (evento) => {
    evento.preventDefault();
    const faltantes = {};
    if (accion === 'corregir' && !correccion.trim())
      faltantes.correccion = 'Escribe el valor corregido.';
    if (accion === 'aceptar' && !nota.trim()) faltantes.nota = 'Escribe una nota para aceptar.';
    setErroresLocales(faltantes);
    if (Object.keys(faltantes).length > 0) return;
    alGuardar(
      accion === 'corregir'
        ? { accion, correccion: correccion.trim(), guardarEquivalencia }
        : { accion, nota: nota.trim() }
    );
  };

  const error = (campo) => erroresLocales[campo] ?? errores?.[campo];

  return (
    <form className={estilos.formularioPanel} onSubmit={guardar} noValidate>
      <ParesClaveValor
        pares={[
          { clave: 'Fila', valor: observacion.fila.numero_fila },
          { clave: 'Campo', valor: observacion.campo },
          { clave: 'Valor del archivo', valor: observacion.valor_archivo ?? '—' },
          { clave: 'Qué corregir', valor: observacion.que_corregir },
          { clave: 'Tipo', valor: TIPOS_OBSERVACION[observacion.tipo] ?? observacion.tipo },
        ]}
      />

      {soloAceptar ? null : (
        <GrupoChipsFiltro etiqueta="Qué quieres hacer">
          <Chip
            esRadio
            texto="Corregir"
            seleccionado={accion === 'corregir'}
            alHacerClic={() => setAccion('corregir')}
          />
          <Chip
            esRadio
            texto="Aceptar sin corregir"
            seleccionado={accion === 'aceptar'}
            alHacerClic={() => setAccion('aceptar')}
          />
        </GrupoChipsFiltro>
      )}

      {accion === 'corregir' ? (
        <>
          <CampoTexto
            etiqueta="Valor corregido"
            valor={correccion}
            alCambiar={setCorreccion}
            mensajeError={error('correccion')}
            maxLength={255}
            ayuda={
              observacion.sugerencia ? 'Escribimos la sugerencia; puedes cambiarla.' : undefined
            }
          />
          {conEquivalencia ? (
            <label className={`${estilos.casilla} texto-cuerpo`}>
              <input
                type="checkbox"
                checked={guardarEquivalencia}
                onChange={(e) => setGuardarEquivalencia(e.target.checked)}
              />
              Guardar equivalencia
            </label>
          ) : null}
          {error('guardar_equivalencia') ? (
            <p role="alert" className={`${estilos.error} texto-secundario`}>
              {error('guardar_equivalencia')}
            </p>
          ) : null}
        </>
      ) : (
        <CampoTexto
          etiqueta="Nota"
          valor={nota}
          alCambiar={setNota}
          mensajeError={error('nota')}
          maxLength={255}
        />
      )}

      {error('accion') ? (
        <p role="alert" className={`${estilos.error} texto-secundario`}>
          {error('accion')}
        </p>
      ) : null}

      <Boton
        type="submit"
        texto={accion === 'corregir' ? 'Guardar corrección' : 'Aceptar con nota'}
        deshabilitado={guardando}
      />
    </form>
  );
}

/**
 * Panel «Corregir fila». `observacion` es un elemento de `GET /cargas/{id}/observaciones`.
 * `alGuardar({ accion, correccion?, nota?, guardarEquivalencia? })`; `errores` son los
 * errores por campo que devolvió el servidor.
 */
export function PanelCorregirFila({ observacion, alCerrar, alGuardar, guardando, errores }) {
  const titulo =
    observacion?.tipo === 'dieta_no_reconocida' ? 'Corregir dieta no reconocida' : 'Corregir fila';
  return (
    <PanelDeslizante abierto={Boolean(observacion)} titulo={titulo} alCerrar={alCerrar}>
      {observacion ? (
        <PanelCorregirFilaContenido
          key={observacion.id}
          observacion={observacion}
          guardando={guardando}
          errores={errores}
          alGuardar={alGuardar}
        />
      ) : null}
    </PanelDeslizante>
  );
}
