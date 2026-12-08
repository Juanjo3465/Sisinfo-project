// Detalle y resolución de una novedad (P9, T6) [API 12].
// Seguimientos (quien la recibe), cerrar muchas_peticiones (Nutrición/Enfermería)
// y resolver con ajuste opcional (líder de hotelería).
import { useState } from 'react';
import { useParams } from 'react-router';
import { ConPermiso } from '../../api/sesion.jsx';
import { Pantalla, SalirSinGuardar } from '../../components/layout/index.js';
import {
  Aviso,
  Boton,
  CampoTexto,
  Chip,
  GrupoChipsFiltro,
  Seccion,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { formatearPesos } from '../../formato.js';
import {
  ETIQUETA_TIPO,
  RESULTADOS_POR_TIPO,
  useAgregarSeguimiento,
  useCerrarNovedad,
  useNovedad,
  useResolverNovedad,
} from './api.js';
import estilos from './Cierre.module.css';

const ETIQUETA_RESULTADO = {
  se_paga: 'Se paga',
  no_se_paga: 'No se paga',
  informativa: 'Cierre informativo',
};

export function DetalleResolverNovedadPage({
  sesion,
  rolBase,
  menu,
  alSalir,
  tema,
  alCambiarTema,
}) {
  const { id } = useParams();
  const novedadId = Number(id);
  const consulta = useNovedad(novedadId);
  const estado = useEstadoDeConsulta(consulta, { estaVacio: () => false });
  const novedad = consulta.data;

  return (
    <Pantalla
      sesion={sesion}
      rolBase={rolBase}
      menu={menu}
      rutaActual={rolBase === 'hoteleria' ? '/hoteleria/novedades' : `/${rolBase}/novedades`}
      horario="NoAplica"
      migas={[
        {
          texto: 'Novedades',
          a: rolBase === 'hoteleria' ? '/hoteleria/novedades' : `/${rolBase}/novedades`,
        },
      ]}
      destinoVolver={rolBase === 'hoteleria' ? '/hoteleria/novedades' : `/${rolBase}/novedades`}
      titulo={novedad ? (ETIQUETA_TIPO[novedad.tipo] ?? 'Novedad') : 'Novedad'}
      alSalir={alSalir}
      tema={tema}
      alCambiarTema={alCambiarTema}
    >
      {!estado.listo ? (
        estado.elemento
      ) : (
        <>
          <Seccion titulo="Qué pasó">
            <p className="texto-cuerpo">{novedad.que_paso}</p>
            {novedad.justificacion_origen ? (
              <p className="texto-secundario">{novedad.justificacion_origen}</p>
            ) : null}
            <p className="texto-secundario">
              {novedad.registros_afectados} registro(s) · Valor en juego{' '}
              {formatearPesos(novedad.valor_en_juego)}
            </p>
            {novedad.resolucion_observacion ? (
              <Aviso tipo="Info" titulo="Resolución">
                {novedad.resolucion_observacion}
              </Aviso>
            ) : null}
          </Seccion>

          <Seguimientos novedadId={novedadId} seguimientos={novedad.seguimientos ?? []} />

          {novedad.estado === 'abierta' && novedad.tipo === 'muchas_peticiones' ? (
            <ConPermiso codigo="novedades.cerrar_muchas_peticiones">
              <CerrarMuchasPeticiones novedadId={novedadId} />
            </ConPermiso>
          ) : null}

          {novedad.estado === 'abierta' && novedad.tipo !== 'muchas_peticiones' ? (
            <ConPermiso codigo="novedades.resolver">
              <ResolverNovedad novedad={novedad} />
            </ConPermiso>
          ) : null}
        </>
      )}
    </Pantalla>
  );
}

function Seguimientos({ novedadId, seguimientos }) {
  const mut = useAgregarSeguimiento(novedadId);
  const [texto, setTexto] = useState('');
  const [error, setError] = useState('');

  const agregar = () => {
    setError('');
    if (!texto.trim()) {
      setError('Escribe el seguimiento.');
      return;
    }
    mut.mutate(texto.trim(), {
      onSuccess: () => setTexto(''),
      onError: (e) => setError(e?.message ?? 'No se pudo guardar.'),
    });
  };

  return (
    <Seccion titulo="Seguimiento">
      {seguimientos.length === 0 ? (
        <p className="texto-secundario">Aún no hay seguimientos.</p>
      ) : (
        <ul className={estilos.listaSeguimientos}>
          {seguimientos.map((s) => (
            <li key={s.id}>
              <span className="texto-cuerpo">{s.descripcion}</span>
              {s.usuario ? <small className="texto-secundario"> · {s.usuario}</small> : null}
            </li>
          ))}
        </ul>
      )}
      {error ? <Aviso tipo="Error" titulo={error} /> : null}
      <CampoTexto
        etiqueta="Nuevo seguimiento"
        nombre="seguimiento"
        valor={texto}
        alCambiar={setTexto}
      />
      <Boton
        tipo="Secundario"
        texto={mut.isPending ? 'Guardando…' : 'Agregar seguimiento'}
        alHacerClic={agregar}
        deshabilitado={mut.isPending}
      />
    </Seccion>
  );
}

function CerrarMuchasPeticiones({ novedadId }) {
  const mut = useCerrarNovedad(novedadId);
  const [obs, setObs] = useState('');
  const [error, setError] = useState('');

  const cerrar = () => {
    setError('');
    if (!obs.trim()) {
      setError('La observación es obligatoria.');
      return;
    }
    mut.mutate(obs.trim(), { onError: (e) => setError(e?.message ?? 'No se pudo cerrar.') });
  };

  return (
    <Seccion titulo="Cerrar la novedad">
      <SalirSinGuardar hayCambios={Boolean(obs)} />
      {error ? <Aviso tipo="Error" titulo={error} /> : null}
      <CampoTexto etiqueta="Observación" nombre="observacion" valor={obs} alCambiar={setObs} />
      <Boton
        tipo="Primario"
        texto={mut.isPending ? 'Cerrando…' : 'Cerrar novedad'}
        alHacerClic={cerrar}
        deshabilitado={mut.isPending}
      />
    </Seccion>
  );
}

function ResolverNovedad({ novedad }) {
  const mut = useResolverNovedad(novedad.id);
  const permitidos = RESULTADOS_POR_TIPO[novedad.tipo] ?? [];
  const exigeAjuste = ['envio_sin_confirmar', 'diferencia_biometrico'];
  const [resultado, setResultado] = useState('');
  const [observacion, setObservacion] = useState('');
  const [valor, setValor] = useState('');
  const [concepto, setConcepto] = useState('menu_medico');
  const [error, setError] = useState('');

  const necesitaAjuste = resultado === 'se_paga' && exigeAjuste.includes(novedad.tipo);

  const resolver = () => {
    setError('');
    if (!resultado) {
      setError('Elige un resultado.');
      return;
    }
    if (!observacion.trim()) {
      setError('La observación es obligatoria.');
      return;
    }
    const cuerpo = { resultado, observacion: observacion.trim() };
    if (necesitaAjuste) {
      if (!valor) {
        setError('El ajuste exige un monto.');
        return;
      }
      cuerpo.ajuste = {
        accion: 'valor',
        observacion: observacion.trim(),
        concepto,
        valor,
      };
    }
    mut.mutate(cuerpo, { onError: (e) => setError(e?.message ?? 'No se pudo resolver.') });
  };

  return (
    <Seccion titulo="Resolver novedad">
      <SalirSinGuardar hayCambios={Boolean(resultado || observacion || valor)} />
      {error ? <Aviso tipo="Error" titulo={error} /> : null}
      <GrupoChipsFiltro etiqueta="Resultado">
        {permitidos.map((r) => (
          <Chip
            key={r}
            texto={ETIQUETA_RESULTADO[r] ?? r}
            esRadio
            seleccionado={resultado === r}
            alHacerClic={() => setResultado(r)}
          />
        ))}
      </GrupoChipsFiltro>
      <CampoTexto
        etiqueta="Observación"
        nombre="observacion"
        valor={observacion}
        alCambiar={setObservacion}
      />
      {necesitaAjuste ? (
        <div className={estilos.rejilla}>
          <CampoTexto
            etiqueta="Monto del ajuste"
            nombre="valor"
            valor={valor}
            alCambiar={setValor}
            placeholder="Ej. 7300.00000"
          />
          <div>
            <label htmlFor="res-concepto" className="texto-etiqueta">
              Concepto
            </label>
            <select
              id="res-concepto"
              value={concepto}
              onChange={(e) => setConcepto(e.target.value)}
            >
              <option value="dieta">Dieta</option>
              <option value="adicional">Adicional</option>
              <option value="menu_medico">Menú de médicos</option>
              <option value="otro">Otro</option>
            </select>
          </div>
        </div>
      ) : null}
      <Boton
        tipo="Primario"
        texto={mut.isPending ? 'Resolviendo…' : 'Resolver novedad'}
        alHacerClic={resolver}
        deshabilitado={mut.isPending}
      />
    </Seccion>
  );
}
