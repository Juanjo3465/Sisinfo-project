import { useState } from 'react';
import {
  AccionEnLinea,
  Aviso,
  Boton,
  CampoTexto,
  Chip,
  GrupoChipsFiltro,
  Seccion,
  Selector,
  Tabla,
  useEstadoDeConsulta,
} from '../../components/ui/index.js';
import { useClaveIdempotencia } from '../../api/ayudas.js';
import { useSesion } from '../../api/sesion.jsx';
import { formatearFechaCorta } from '../../formato.js';
import {
  useCatalogo,
  useCrearEquivalencia,
  useEditarEquivalencia,
  useEquivalencias,
  useFranjasPacientes,
} from './api.js';
import { PantallaProgramacion } from './PantallaProgramacion.jsx';
import { TIPOS_EQUIVALENCIA } from './textos.js';
import estilos from './Programacion.module.css';

const TAMANO = 25;
const CATEGORIA_POR_TIPO = { dieta: 'dieta', derivacion: 'dieta', adicional: 'adicional' };

function opcionesDestino(tipo, catalogo, franjas) {
  if (tipo === 'franja') return franjas.map((f) => ({ valor: String(f.id), etiqueta: f.nombre }));
  return catalogo
    .filter((m) => m.categoria === CATEGORIA_POR_TIPO[tipo])
    .map((m) => ({ valor: String(m.id), etiqueta: m.nombre }));
}

function destinoDe(tipo, valor) {
  const id = valor ? Number(valor) : null;
  return tipo === 'franja'
    ? { franja_id: id, menu_dieta_id: null }
    : { menu_dieta_id: id, franja_id: null };
}

function FormularioNueva({ catalogo, franjas, alGuardar, alCerrar, ocupado }) {
  const [tipo, setTipo] = useState('dieta');
  const [texto, setTexto] = useState('');
  const [destino, setDestino] = useState('');
  const esDerivacion = tipo === 'derivacion';
  const valido = texto.trim().length > 0 && (esDerivacion || Boolean(destino));
  return (
    <Seccion titulo="Nueva equivalencia">
      <div className={estilos.filtros}>
        <Selector
          etiqueta="Tipo"
          valor={tipo}
          opciones={Object.entries(TIPOS_EQUIVALENCIA).map(([valor, etiqueta]) => ({
            valor,
            etiqueta,
          }))}
          alCambiar={(valor) => {
            setTipo(valor);
            setDestino('');
          }}
          mostrarAyuda={false}
        />
        <CampoTexto
          etiqueta="Texto como llega en la lista"
          valor={texto}
          alCambiar={setTexto}
          placeholder="Por ejemplo: HIPOSOD."
          mostrarAyuda={false}
        />
        {esDerivacion ? null : (
          <Selector
            etiqueta="Equivale a"
            valor={destino}
            placeholder="Elige"
            opciones={opcionesDestino(tipo, catalogo, franjas)}
            alCambiar={setDestino}
            mostrarAyuda={false}
          />
        )}
      </div>
      <div className={estilos.acciones}>
        <Boton
          texto="Guardar equivalencia"
          deshabilitado={!valido || ocupado}
          alHacerClic={() => alGuardar({ tipo, texto: texto.trim(), ...destinoDe(tipo, destino) })}
        />
        <Boton tipo="Secundario" texto="Cancelar" alHacerClic={alCerrar} />
      </div>
    </Seccion>
  );
}

function FormularioEditar({ equivalencia, catalogo, franjas, alGuardar, alCerrar, ocupado }) {
  const inicial = String(equivalencia.franja_id ?? equivalencia.menu_dieta_id ?? '');
  const [destino, setDestino] = useState(inicial);
  const [activa, setActiva] = useState(equivalencia.activa ? 'si' : 'no');
  const [motivo, setMotivo] = useState('');
  const esDerivacion = equivalencia.tipo === 'derivacion';
  const valido = motivo.trim().length >= 3 && (esDerivacion || Boolean(destino));
  return (
    <Seccion titulo={`Editar «${equivalencia.texto}»`}>
      <div className={estilos.filtros}>
        {esDerivacion ? null : (
          <Selector
            etiqueta="Equivale a"
            valor={destino}
            opciones={opcionesDestino(equivalencia.tipo, catalogo, franjas)}
            alCambiar={setDestino}
            mostrarAyuda={false}
          />
        )}
        <Selector
          etiqueta="Estado de la equivalencia"
          valor={activa}
          opciones={[
            { valor: 'si', etiqueta: 'Activa' },
            { valor: 'no', etiqueta: 'Inactiva' },
          ]}
          alCambiar={setActiva}
          mostrarAyuda={false}
        />
        <CampoTexto
          etiqueta="Motivo del cambio"
          valor={motivo}
          alCambiar={setMotivo}
          placeholder="Por ejemplo: la abreviatura era de otra dieta"
          mostrarAyuda={false}
        />
      </div>
      <div className={estilos.acciones}>
        <Boton
          texto="Guardar cambios"
          deshabilitado={!valido || ocupado}
          alHacerClic={() =>
            alGuardar({
              ...destinoDe(equivalencia.tipo, destino),
              activa: activa === 'si',
              motivo: motivo.trim(),
              version: equivalencia.version,
            })
          }
        />
        <Boton tipo="Secundario" texto="Cancelar" alHacerClic={alCerrar} />
      </div>
    </Seccion>
  );
}

export function EquivalenciasPage({ propsPantalla }) {
  const { puede } = useSesion();
  const puedeEditar = puede('equivalencias.editar');
  const [filtros, setFiltros] = useState({ tipo: '', activa: 'true', q: '', pagina: 1 });
  const [formulario, setFormulario] = useState(null);
  const [resultado, setResultado] = useState(null);
  const consulta = useEquivalencias({
    tipo: filtros.tipo,
    activa: filtros.activa,
    q: filtros.q || undefined,
    pagina: filtros.pagina,
    tamano: TAMANO,
  });
  const catalogo = useCatalogo();
  const franjasConsulta = useFranjasPacientes();
  const listaCatalogo = catalogo.data ?? [];
  const franjas = franjasConsulta.data ?? [];
  const nombres = {
    menu: Object.fromEntries(listaCatalogo.map((m) => [m.id, m.nombre])),
    franja: Object.fromEntries(franjas.map((f) => [f.id, f.nombre])),
  };
  const crear = useCrearEquivalencia();
  const editar = useEditarEquivalencia();
  const clave = useClaveIdempotencia();
  const cambiar = (cambios) => setFiltros({ ...filtros, ...cambios, pagina: 1 });
  const estado = useEstadoDeConsulta(consulta, {
    tituloVacio: 'Sin equivalencias',
    detalleVacio: 'No hay equivalencias con estos filtros.',
  });

  const guardarNueva = async (cuerpo) => {
    try {
      await crear.mutateAsync({ cuerpo, claveIdempotencia: clave.clave });
      clave.renovar();
      setFormulario(null);
      setResultado({ esError: false, mensaje: `«${cuerpo.texto}» quedó guardada` });
    } catch (error) {
      clave.renovar();
      setResultado({ esError: true, mensaje: error.message });
    }
  };

  const guardarEdicion = async (equivalencia, cuerpo) => {
    try {
      await editar.mutateAsync({ id: equivalencia.id, cuerpo });
      setFormulario(null);
      setResultado({ esError: false, mensaje: `«${equivalencia.texto}» quedó actualizada` });
    } catch (error) {
      setResultado({ esError: true, mensaje: error.message });
    }
  };

  const destinoTexto = (e) =>
    e.franja_id
      ? (nombres.franja[e.franja_id] ?? `Franja ${e.franja_id}`)
      : (nombres.menu[e.menu_dieta_id] ?? '—');

  return (
    <PantallaProgramacion
      propsPantalla={propsPantalla}
      titulo="Equivalencias de textos"
      subtitulo="Cómo se lee cada texto de las listas de Dinámica"
      migas={[
        { texto: 'Configuración', a: '/nutricion/configuracion' },
        { texto: 'Equivalencias de textos' },
      ]}
      accionPrimaria={
        puedeEditar
          ? { texto: 'Nueva equivalencia', alHacerClic: () => setFormulario({ modo: 'nueva' }) }
          : undefined
      }
    >
      {resultado ? (
        <Aviso
          tipo={resultado.esError ? 'Error' : 'Info'}
          titulo={resultado.esError ? 'No se pudo guardar' : resultado.mensaje}
          detalle={resultado.esError ? resultado.mensaje : undefined}
        />
      ) : null}
      {formulario?.modo === 'nueva' ? (
        <FormularioNueva
          catalogo={listaCatalogo}
          franjas={franjas}
          alGuardar={guardarNueva}
          alCerrar={() => setFormulario(null)}
          ocupado={crear.isPending}
        />
      ) : null}
      {formulario?.modo === 'editar' ? (
        <FormularioEditar
          key={formulario.equivalencia.id}
          equivalencia={formulario.equivalencia}
          catalogo={listaCatalogo}
          franjas={franjas}
          alGuardar={(cuerpo) => guardarEdicion(formulario.equivalencia, cuerpo)}
          alCerrar={() => setFormulario(null)}
          ocupado={editar.isPending}
        />
      ) : null}
      <GrupoChipsFiltro etiqueta="Tipo">
        {[['', 'Todas'], ...Object.entries(TIPOS_EQUIVALENCIA)].map(([valor, etiqueta]) => (
          <Chip
            key={valor || 'todas'}
            texto={etiqueta}
            esRadio
            seleccionado={filtros.tipo === valor}
            alHacerClic={() => cambiar({ tipo: valor })}
          />
        ))}
      </GrupoChipsFiltro>
      <div className={estilos.filtros}>
        <CampoTexto
          etiqueta="Buscar texto"
          valor={filtros.q}
          alCambiar={(q) => cambiar({ q })}
          mostrarAyuda={false}
        />
        <Selector
          etiqueta="Estado"
          valor={filtros.activa}
          opciones={[
            { valor: 'true', etiqueta: 'Activas' },
            { valor: 'false', etiqueta: 'Inactivas' },
          ]}
          placeholder="Todas"
          alCambiar={(activa) => cambiar({ activa })}
          mostrarAyuda={false}
        />
      </div>
      {estado.listo ? (
        <Tabla
          columnas={[
            { clave: 'texto', titulo: 'Texto' },
            { clave: 'tipo', titulo: 'Tipo' },
            { clave: 'destino', titulo: 'Equivale a' },
            { clave: 'estado', titulo: 'Estado' },
            { clave: 'creada', titulo: 'Creada' },
            ...(puedeEditar
              ? [
                  {
                    clave: 'accion',
                    titulo: 'Acción',
                    render: (fila) => (
                      <AccionEnLinea
                        texto="Editar"
                        nombreAccesible={`Editar ${fila.texto}`}
                        alHacerClic={() =>
                          setFormulario({ modo: 'editar', equivalencia: fila.original })
                        }
                      />
                    ),
                  },
                ]
              : []),
          ]}
          filas={consulta.data.elementos.map((e) => ({
            id: e.id,
            texto: e.texto,
            tipo: TIPOS_EQUIVALENCIA[e.tipo] ?? e.tipo,
            destino: destinoTexto(e),
            estado: e.activa ? 'Activa' : 'Inactiva',
            creada: formatearFechaCorta(e.creada_en),
            original: e,
          }))}
          paginacion={{
            pagina: filtros.pagina,
            totalPaginas: Math.max(1, Math.ceil((consulta.data.total ?? 0) / TAMANO)),
            tamano: TAMANO,
          }}
          alCambiarPagina={(pagina) => setFiltros({ ...filtros, pagina })}
          mapearAMovil={(fila) => ({
            titulo: fila.texto,
            detalle: `${fila.tipo} → ${fila.destino}`,
            valor: fila.estado,
            alHacerClic: puedeEditar
              ? () => setFormulario({ modo: 'editar', equivalencia: fila.original })
              : undefined,
          })}
        />
      ) : (
        estado.elemento
      )}
    </PantallaProgramacion>
  );
}
