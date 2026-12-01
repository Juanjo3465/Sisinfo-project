import { useState } from 'react';
import {
  AccionEnLinea,
  Aviso,
  Boton,
  CampoTexto,
  Chip,
  DialogoConfirmacion,
  EstadoComida,
  FilaLista,
  GraficaBarras,
  GrupoChipsFiltro,
  Icono,
  Notificacion,
  OpcionLista,
  PanelDeslizante,
  ParesClaveValor,
  RielPasos,
  Seccion,
  Tabla,
  TarjetaIndicador,
  ZonaCarga,
} from '../components/ui/index.js';
import { BarraPestanas, MenuSecciones, Miga, Pase } from '../components/layout/index.js';

export function PaginaComponentes() {
  const [dialogoAbierto, setDialogoAbierto] = useState(false);
  const [panelAbierto, setPanelAbierto] = useState(false);
  const [filtro, setFiltro] = useState('Todas');
  const [tema, setTema] = useState('claro');

  const alternarTema = () => {
    const siguiente = tema === 'claro' ? 'oscuro' : 'claro';
    setTema(siguiente);
    document.documentElement.setAttribute('data-tema', siguiente);
  };

  return (
    <div>
      <Pase
        sesion="Nutrición clínica · M. López"
        horario="Oculto"
        tema={tema}
        alCambiarTema={alternarTema}
        alAbrirAyuda={() => setPanelAbierto(true)}
        alSalir={() => {}}
      />
      <MenuSecciones
        rutaActual="/_componentes"
        items={[
          { id: 'prog', texto: 'Programación de hoy', a: '/_componentes' },
          { id: 'pet', texto: 'Peticiones extra', a: '/_componentes#peticiones' },
          {
            id: 'hist',
            texto: 'Historiales',
            subitems: [{ texto: 'Historial de dietas', a: '/_componentes#dietas' }],
          },
        ]}
      />

      <main style={{ padding: 'var(--espacio-24)' }}>
        <Miga items={[{ texto: 'Inicio', a: '/' }, { texto: 'Componentes SGDA v3' }]} />
        <h1 className="texto-display-l">Muestra de componentes SGDA v3</h1>

        <Seccion titulo="Botones y acciones">
          <div style={{ display: 'flex', gap: 'var(--espacio-12)', flexWrap: 'wrap' }}>
            <Boton tipo="Primario" texto="Publicar v5" />
            <Boton tipo="Secundario" texto="Cancelar" />
            <Boton tipo="Alerta" texto="Cancelar dieta" />
            <Boton
              tipo="Primario"
              texto="Publicar"
              deshabilitado
              notaDeshabilitado="Falta corregir 2 dietas"
            />
            <AccionEnLinea texto="Ver detalle de la cama 405" alHacerClic={() => {}} />
          </div>
        </Seccion>

        <Seccion titulo="Chips y estados">
          <GrupoChipsFiltro etiqueta="Filtro de ejemplo">
            {['Todas', 'Pendientes', 'Con novedad'].map((op) => (
              <Chip
                key={op}
                esRadio
                texto={op}
                tipo={filtro === op ? 'FiltroActivo' : 'Filtro'}
                seleccionado={filtro === op}
                alHacerClic={() => setFiltro(op)}
              />
            ))}
          </GrupoChipsFiltro>
          <div style={{ display: 'flex', gap: 'var(--espacio-12)', flexWrap: 'wrap' }}>
            <Chip tipo="EnLinea" texto="En línea" />
            <Chip tipo="Contingencia" texto="Contingencia" />
            <Chip tipo="Plantilla" texto="Plantilla" />
            <Chip tipo="Cambio" texto="Cambio" />
          </div>
          <div style={{ display: 'flex', gap: 'var(--espacio-16)', flexWrap: 'wrap' }}>
            <EstadoComida estado="Programada" />
            <EstadoComida estado="Enviada" />
            <EstadoComida estado="Consumida" />
            <EstadoComida estado="Novedad" />
            <EstadoComida estado="Cambio" tamano="L" />
          </div>
          <div style={{ display: 'flex', gap: 'var(--espacio-12)', alignItems: 'center' }}>
            {[
              'Advertencia',
              'Error',
              'Informacion',
              'Exito',
              'Mensaje',
              'Programada',
              'Enviada',
              'Cambio',
            ].map((t) => (
              <Icono key={t} tipo={t} etiqueta={t} />
            ))}
          </div>
        </Seccion>

        <Seccion titulo="Avisos e indicadores">
          <Aviso
            tipo="Info"
            titulo="Periodo abierto"
            detalle="Los cambios se reflejan en el corte."
          />
          <Aviso tipo="Atencion" titulo="2 inconsistencias" detalle="Revisa antes de publicar." />
          <Aviso tipo="Error" titulo="No se pudo guardar" detalle="Intenta nuevamente." />
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(12rem, 1fr))',
              gap: 'var(--espacio-16)',
            }}
          >
            <TarjetaIndicador
              titulo="Programadas"
              valor="148"
              detalle="Almuerzo de hoy"
              tono="Neutro"
            />
            <TarjetaIndicador
              titulo="Inconsistencias"
              valor="3"
              detalle="Por corregir"
              tono="Atencion"
              accion={{ texto: 'Ver inconsistencias', alHacerClic: () => {} }}
            />
            <TarjetaIndicador titulo="Sin entregar" valor="1" detalle="Cama 405" tono="Error" />
            <TarjetaIndicador titulo="Enviadas" valor="144" detalle="Confirmadas" tono="Exito" />
          </div>
        </Seccion>

        <Seccion titulo="Formulario, carga, diálogo y panel">
          <CampoTexto etiqueta="Fecha de servicio" fecha ayuda="Usa el calendario." />
          <CampoTexto etiqueta="Observación" opcional mensajeError="Campo con error de ejemplo" />
          <ZonaCarga alElegirArchivo={() => {}} />
          <div style={{ display: 'flex', gap: 'var(--espacio-12)' }}>
            <Boton
              tipo="Secundario"
              texto="Abrir diálogo"
              alHacerClic={() => setDialogoAbierto(true)}
            />
            <Boton
              tipo="Secundario"
              texto="Abrir panel"
              alHacerClic={() => setPanelAbierto(true)}
            />
          </div>
          <Notificacion
            mensaje="Dieta cancelada"
            mostrarAccion
            accion={{ texto: 'Deshacer', alHacerClic: () => {} }}
          />
        </Seccion>

        <Seccion titulo="Listas, tabla, riel, pares y gráfica">
          <RielPasos pasos={['Cargar archivo', 'Revisar filas', 'Publicar']} pasoActual={1} />
          <ParesClaveValor
            pares={[
              { clave: 'Cama', valor: '405' },
              { clave: 'Dieta', valor: 'Hiposódica' },
            ]}
          />
          <div role="listbox" aria-label="Opciones de ejemplo">
            <OpcionLista
              titulo="Cama 405 · Piso 4"
              descripcion="Pediatría · Prioridad alta"
              alHacerClic={() => {}}
            />
          </div>
          <FilaLista
            titulo="Cama 405"
            detalle="Almuerzo · Hiposódica"
            valor="Ver detalle"
            alHacerClic={() => {}}
          />
          <GraficaBarras
            elementos={[
              { etiqueta: 'Desayuno', valor: 140 },
              { etiqueta: 'Almuerzo (novedad)', valor: 18, problema: true },
            ]}
          />
          <Tabla
            columnas={[
              { clave: 'cama', titulo: 'Cama' },
              { clave: 'dieta', titulo: 'Dieta' },
            ]}
            filas={[
              {
                id: '1',
                cama: 'Piso 4',
                dieta: '2 dietas',
                resaltado: 'azul',
                hijos: [{ id: '1-1', cama: '405', dieta: 'Hiposódica' }],
              },
            ]}
            paginacion={{ pagina: 1, totalPaginas: 3, tamano: 25 }}
            alCambiarPagina={() => {}}
            alCambiarTamano={() => {}}
          />
        </Seccion>
      </main>

      <BarraPestanas
        rutaActual="/_componentes"
        pestanas={[
          { id: 'prog', texto: 'Programación', a: '/_componentes' },
          { id: 'pet', texto: 'Peticiones', a: '/_componentes#peticiones' },
          { id: 'mas', texto: 'Más', alAbrir: true },
        ]}
        alAbrirHoja={() => setPanelAbierto(true)}
      />

      <DialogoConfirmacion
        abierto={dialogoAbierto}
        titulo="¿Cancelar dieta?"
        mensaje="Esta acción deja la dieta anulada para la franja."
        textoConfirmar="Sí, cancelar dieta"
        tipoConfirmar="Alerta"
        alCancelar={() => setDialogoAbierto(false)}
        alConfirmar={() => setDialogoAbierto(false)}
      />

      <PanelDeslizante
        abierto={panelAbierto}
        titulo="Panel de ejemplo"
        alCerrar={() => setPanelAbierto(false)}
      >
        <p className="texto-cuerpo">
          Contenido del panel lateral en escritorio y hoja inferior en móvil.
        </p>
      </PanelDeslizante>
    </div>
  );
}
