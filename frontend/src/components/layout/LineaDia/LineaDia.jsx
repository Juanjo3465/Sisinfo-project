import estilos from './LineaDia.module.css';

const FRANJAS_POR_DEFECTO = [
  { id: 'desayuno', nombre: 'Desayuno', hora: '07:00', estado: 'pasada' },
  { id: 'media_manana', nombre: 'Media mañana', hora: '10:00', estado: 'pasada' },
  { id: 'almuerzo', nombre: 'Almuerzo', hora: '12:00', estado: 'actual' },
  { id: 'onces', nombre: 'Onces', hora: '15:00', estado: 'proxima' },
  { id: 'cena', nombre: 'Cena', hora: '18:00', estado: 'proxima' },
  { id: 'refrigerio', nombre: 'Refrigerio', hora: '21:00', estado: 'proxima' },
];

export function LineaDia({ franjas = FRANJAS_POR_DEFECTO, className = '' }) {
  return (
    <div aria-label="Horario del día" className={`${estilos.linea} ${className}`.trim()}>
      {franjas.map((f) => {
        const esActual = f.estado === 'actual' || f.actual;
        return (
          <div
            key={f.id ?? f.nombre}
            className={`${estilos.franja} ${esActual ? estilos.actual : ''}`}
          >
            <span className="texto-leyenda-fuerte">{f.nombre}</span>
            <span className="texto-dato-pequeno">{f.hora}</span>
          </div>
        );
      })}
    </div>
  );
}
