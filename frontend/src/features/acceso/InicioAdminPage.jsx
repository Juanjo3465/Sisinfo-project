import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';
import { ConPermiso } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import { Aviso, Boton, CampoTexto, Seccion } from '../../components/ui/index.js';
import { PanelDeInicio } from '../inicio/index.js';
import estilos from './Acceso.module.css';

export function InicioAdminPage({
  sesion,
  rolBase,
  menu,
  rutaActual = '/admin/inicio',
  alSalir,
  tema,
  alCambiarTema,
}) {
  const qc = useQueryClient();
  const [minutos, setMinutos] = useState('');
  const [motivo, setMotivo] = useState('');
  const [mensajeCfg, setMensajeCfg] = useState('');
  const [errorCfg, setErrorCfg] = useState('');

  const cfgQuery = useQuery({
    queryKey: ['core', 'configuracion'],
    queryFn: () => api('/configuracion'),
  });

  const listaCfg = Array.isArray(cfgQuery.data?.elementos)
    ? cfgQuery.data.elementos
    : Array.isArray(cfgQuery.data?.parametros)
      ? cfgQuery.data.parametros
      : Array.isArray(cfgQuery.data)
        ? cfgQuery.data
        : [];
  const paramInactividad = listaCfg.find((p) => p.clave === 'sesion_inactividad_min') ?? null;

  const valorActual = minutos !== '' ? minutos : String(paramInactividad?.valor ?? '10');

  const mutCfg = useMutation({
    mutationFn: ({ nuevoValor, motivoCambio }) =>
      api('/configuracion/sesion_inactividad_min', {
        metodo: 'PATCH',
        cuerpo: {
          valor: String(nuevoValor),
          version: paramInactividad?.version ?? 1,
          motivo: motivoCambio,
        },
      }),
    onSuccess: () => {
      setErrorCfg('');
      setMensajeCfg('Tiempo de inactividad actualizado.');
      setMinutos('');
      setMotivo('');
      qc.invalidateQueries({ queryKey: ['core', 'configuracion'] });
    },
    onError: (err) => {
      setMensajeCfg('');
      setErrorCfg(err?.message || 'No se pudo actualizar el parámetro.');
    },
  });

  const guardarInactividad = (e) => {
    e.preventDefault();
    setErrorCfg('');
    setMensajeCfg('');
    const motivoLimpio = motivo.trim();
    if (motivoLimpio.length < 3) {
      setErrorCfg('Ingresa un motivo de al menos 3 caracteres.');
      return;
    }
    mutCfg.mutate({ nuevoValor: valorActual, motivoCambio: motivoLimpio });
  };

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rutaActual}
      horario="NoAplica"
      titulo="Inicio"
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      <PanelDeInicio />

      <ConPermiso codigo="configuracion.editar_sesion">
        <Seccion titulo="Seguridad de sesión">
          {errorCfg ? <Aviso tipo="Error" titulo={errorCfg} /> : null}
          {mensajeCfg ? <Aviso tipo="Info" titulo={mensajeCfg} /> : null}
          <form onSubmit={guardarInactividad} className={estilos.formulario} noValidate>
            <div className={estilos.rejillaFormulario}>
              <CampoTexto
                etiqueta="Tiempo de inactividad (minutos)"
                nombre="sesion_inactividad_min"
                tipo="number"
                valor={valorActual}
                alCambiar={setMinutos}
                ayuda="Cierra la sesión automáticamente tras este tiempo sin actividad."
              />
              <CampoTexto
                etiqueta="Motivo del cambio"
                nombre="motivo"
                valor={motivo}
                alCambiar={setMotivo}
                placeholder="Ej. Ajuste de política de seguridad"
              />
            </div>
            <div className={estilos.filaAcciones}>
              <Boton
                type="submit"
                tipo="Secundario"
                texto={mutCfg.isPending ? 'Guardando…' : 'Guardar tiempo de sesión'}
                deshabilitado={mutCfg.isPending || !paramInactividad}
              />
            </div>
          </form>
        </Seccion>
      </ConPermiso>
    </Pantalla>
  );
}
