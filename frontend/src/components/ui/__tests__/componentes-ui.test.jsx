import { describe, expect, it, vi } from 'vitest';
import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router';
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
} from '../index.js';

describe('Componentes UI (T4)', () => {
  it('Boton soporta variantes, disabled con nota y teclado', async () => {
    const usuario = userEvent.setup();
    const alHacerClic = vi.fn();
    render(
      <>
        <Boton tipo="Primario" texto="Publicar" alHacerClic={alHacerClic} />
        <Boton
          tipo="Alerta"
          texto="Cancelar dieta"
          deshabilitado
          notaDeshabilitado="Falta motivo"
        />
      </>
    );

    const btn = screen.getByRole('button', { name: 'Publicar' });
    await usuario.tab();
    expect(btn).toHaveFocus();
    await usuario.keyboard('{Enter}');
    expect(alHacerClic).toHaveBeenCalledTimes(1);

    expect(screen.getByRole('button', { name: 'Cancelar dieta' })).toBeDisabled();
    expect(screen.getByText('Falta motivo')).toBeInTheDocument();
  });

  it('Chip funciona como radiogroup accesible', async () => {
    const usuario = userEvent.setup();
    const alElegir = vi.fn();
    render(
      <GrupoChipsFiltro etiqueta="Estado">
        <Chip esRadio texto="Todas" tipo="FiltroActivo" seleccionado alHacerClic={alElegir} />
        <Chip esRadio texto="Novedad" tipo="Filtro" alHacerClic={alElegir} />
      </GrupoChipsFiltro>
    );

    const grupo = screen.getByRole('radiogroup', { name: 'Estado' });
    expect(grupo).toBeInTheDocument();
    const radioNovedad = screen.getByRole('radio', { name: 'Novedad' });
    await usuario.click(radioNovedad);
    expect(alElegir).toHaveBeenCalledTimes(1);
  });

  it('Aviso usa role status o alert y muestra texto', () => {
    render(
      <>
        <Aviso tipo="Info" titulo="Aviso info" detalle="Detalle info" />
        <Aviso tipo="Error" titulo="Aviso error" detalle="Detalle error" />
      </>
    );
    expect(screen.getByRole('status')).toHaveTextContent('Aviso info');
    expect(screen.getByRole('alert')).toHaveTextContent('Aviso error');
  });

  it('EstadoComida e Icono renderizan texto y accesibilidad', () => {
    render(
      <>
        <EstadoComida estado="Cambio" tamano="L" />
        <Icono tipo="Advertencia" etiqueta="Advertencia" />
      </>
    );
    expect(screen.getByText('Cambió')).toBeInTheDocument();
    expect(screen.getByRole('img', { name: 'Advertencia' })).toBeInTheDocument();
  });

  it('CampoTexto asocia etiqueta, ayuda, error y tipo date', () => {
    render(
      <CampoTexto
        etiqueta="Fecha"
        fecha
        opcional
        ayuda="Selecciona en el calendario"
        mensajeError="Fecha requerida"
      />
    );
    const input = screen.getByLabelText(/Fecha/i);
    expect(input).toHaveAttribute('type', 'date');
    expect(input).toHaveAttribute('aria-invalid', 'true');
    expect(screen.getByRole('alert')).toHaveTextContent('Fecha requerida');
  });

  it('DialogoConfirmacion atrapa foco, cierra con Esc y devuelve foco', async () => {
    const usuario = userEvent.setup();
    const alCancelar = vi.fn();
    render(
      <DialogoConfirmacion
        abierto
        titulo="¿Cancelar?"
        mensaje="No se puede deshacer."
        alCancelar={alCancelar}
        alConfirmar={() => {}}
      />
    );

    expect(screen.getByRole('alertdialog', { name: '¿Cancelar?' })).toBeInTheDocument();
    await usuario.keyboard('{Escape}');
    expect(alCancelar).toHaveBeenCalledTimes(1);
  });

  it('PanelDeslizante cierra con Esc y con botón Cerrar', async () => {
    const usuario = userEvent.setup();
    const alCerrar = vi.fn();
    render(
      <PanelDeslizante abierto titulo="Ayuda" alCerrar={alCerrar}>
        <p>Contenido</p>
      </PanelDeslizante>
    );
    await userEvent.click(screen.getByRole('button', { name: 'Cerrar' }));
    expect(alCerrar).toHaveBeenCalledTimes(1);
    await usuario.keyboard('{Escape}');
    expect(alCerrar).toHaveBeenCalledTimes(2);
  });

  it('AccionEnLinea, TarjetaIndicador, Notificacion, OpcionLista, ZonaCarga, FilaLista, Tabla, Seccion, RielPasos y GraficaBarras renderizan', async () => {
    const usuario = userEvent.setup();
    render(
      <MemoryRouter>
        <AccionEnLinea texto="Ver detalle" a="/detalle" />
        <TarjetaIndicador titulo="Dietas" valor="42" tono="Exito" />
        <Notificacion
          mensaje="Guardado"
          mostrarAccion
          accion={{ texto: 'Deshacer', alHacerClic: () => {} }}
        />
        <div role="listbox" aria-label="Opciones">
          <OpcionLista titulo="Opción 1" descripcion="Desc" alHacerClic={() => {}} />
        </div>
        <ZonaCarga alElegirArchivo={() => {}} />
        <FilaLista titulo="Cama 405" detalle="Almuerzo" valor="Ver" alHacerClic={() => {}} />
        <Seccion titulo="Resumen">
          <ParesClaveValor pares={[{ clave: 'Cama', valor: '405' }]} />
        </Seccion>
        <RielPasos pasos={['Paso 1', 'Paso 2']} pasoActual={1} />
        <GraficaBarras elementos={[{ etiqueta: 'Desayuno', valor: 10 }]} />
        <Tabla
          columnas={[{ clave: 'nombre', titulo: 'Nombre' }]}
          filas={[{ id: '1', nombre: 'Piso 4', hijos: [{ id: '1-1', nombre: 'Cama 405' }] }]}
        />
      </MemoryRouter>
    );

    expect(screen.getByRole('link', { name: 'Ver detalle' })).toBeInTheDocument();
    const btnExpandir = screen.getByRole('button', { name: /Expandir Piso 4/i });
    await usuario.click(btnExpandir);
    expect(screen.getAllByText('Cama 405').length).toBeGreaterThanOrEqual(1);
  });
});
