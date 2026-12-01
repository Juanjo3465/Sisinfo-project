import { useState } from 'react';
import { Boton } from '../../ui/Boton/Boton.jsx';
import { FilaLista } from '../../ui/FilaLista/FilaLista.jsx';
import { PanelDeslizante } from '../../ui/PanelDeslizante/PanelDeslizante.jsx';
import { BarraPestanas } from '../BarraPestanas/BarraPestanas.jsx';
import { MenuSecciones } from '../MenuSecciones/MenuSecciones.jsx';
import { Miga } from '../Miga/Miga.jsx';
import { PanelAyuda } from '../PanelAyuda/PanelAyuda.jsx';
import { Pase } from '../Pase/Pase.jsx';
import estilos from './Pantalla.module.css';

export function Pantalla({
  sesion,
  rolBase = 'nutricion',
  menu = { inicio: '/', secciones: [], pestanasMovil: [], masMovil: [] },
  rutaActual = '/',
  horario = 'NoAplica',
  franjas,
  migas,
  alVolver,
  destinoVolver,
  titulo,
  subtitulo,
  estado,
  accionPrimaria,
  accionesSecundarias,
  slotCampana,
  contenidoAyuda,
  alSalir,
  tema = 'claro',
  alCambiarTema,
  children,
}) {
  const [hojaAbierta, setHojaAbierta] = useState(null);
  const [ayudaAbierta, setAyudaAbierta] = useState(false);

  const subitemsPorId = (id) => menu.secciones?.find((s) => s.id === id)?.subitems ?? [];

  const tituloHoja =
    hojaAbierta === 'mas'
      ? 'Más opciones'
      : hojaAbierta === 'historiales'
        ? 'Historiales'
        : hojaAbierta === 'medicos'
          ? 'Médicos'
          : '';

  return (
    <div className={estilos.pantalla}>
      <Pase
        sesion={sesion}
        inicioRuta={menu.inicio}
        horario={horario}
        franjas={franjas}
        alAbrirAyuda={() => setAyudaAbierta(true)}
        alSalir={alSalir}
        tema={tema}
        alCambiarTema={alCambiarTema}
        slotCampana={slotCampana}
      />

      <MenuSecciones items={menu.secciones} rutaActual={rutaActual} />

      <main className={estilos.principal}>
        {migas || alVolver || destinoVolver ? (
          <Miga items={migas} alVolver={alVolver} destinoVolver={destinoVolver} />
        ) : null}

        <header className={estilos.titular}>
          <div className={estilos.titularTextos}>
            <div className={estilos.tituloFila}>
              <h1 className={`${estilos.titulo} texto-display-l`}>{titulo}</h1>
              {estado}
            </div>
            {subtitulo ? (
              <p className={`${estilos.subtitulo} texto-secundario`}>{subtitulo}</p>
            ) : null}
          </div>

          {accionPrimaria || accionesSecundarias ? (
            <div className={estilos.acciones}>
              {accionPrimaria ? <Boton tipo="Primario" {...accionPrimaria} /> : null}
              {accionesSecundarias}
            </div>
          ) : null}
        </header>

        <div className={estilos.contenido}>{children}</div>
      </main>

      <BarraPestanas
        pestanas={menu.pestanasMovil}
        rutaActual={rutaActual}
        alAbrirHoja={(id) => setHojaAbierta(id)}
      />

      <PanelDeslizante
        abierto={Boolean(hojaAbierta)}
        titulo={tituloHoja}
        alCerrar={() => setHojaAbierta(null)}
      >
        {hojaAbierta === 'mas' ? (
          <div className={estilos.listaHoja}>
            {menu.masMovil?.map((item) => (
              <FilaLista
                key={item.id}
                titulo={item.texto}
                a={item.alAbrir ? undefined : item.a}
                alHacerClic={
                  item.alAbrir ? () => setHojaAbierta(item.id) : () => setHojaAbierta(null)
                }
              />
            ))}
            {alCambiarTema ? (
              <FilaLista
                titulo={tema === 'oscuro' ? 'Cambiar a modo claro' : 'Cambiar a modo oscuro'}
                alHacerClic={() => {
                  alCambiarTema();
                  setHojaAbierta(null);
                }}
              />
            ) : null}
            <FilaLista
              titulo="Ayuda"
              alHacerClic={() => {
                setHojaAbierta(null);
                setAyudaAbierta(true);
              }}
            />
            <FilaLista titulo="Mi cuenta" a="/cuenta" alHacerClic={() => setHojaAbierta(null)} />
            <FilaLista
              titulo="Salir"
              alHacerClic={() => {
                setHojaAbierta(null);
                alSalir?.();
              }}
            />
          </div>
        ) : (
          <div className={estilos.listaHoja}>
            {subitemsPorId(hojaAbierta).map((sub) => (
              <FilaLista
                key={sub.a}
                titulo={sub.texto}
                a={sub.a}
                alHacerClic={() => setHojaAbierta(null)}
              />
            ))}
          </div>
        )}
      </PanelDeslizante>

      {contenidoAyuda ? (
        <PanelDeslizante
          abierto={ayudaAbierta}
          titulo="Ayuda"
          alCerrar={() => setAyudaAbierta(false)}
        >
          {contenidoAyuda}
        </PanelDeslizante>
      ) : (
        <PanelAyuda
          abierto={ayudaAbierta}
          rolBase={rolBase}
          rutaActual={rutaActual}
          alCerrar={() => setAyudaAbierta(false)}
        />
      )}
    </div>
  );
}
