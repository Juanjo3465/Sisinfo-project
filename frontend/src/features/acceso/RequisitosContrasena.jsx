import { Icono } from '../../components/ui/index.js';
import { REQUISITOS_CONTRASENA } from './politicaContrasena.js';
import estilos from './Acceso.module.css';

export function RequisitosContrasena({ clave = '' }) {
  return (
    <ul className={estilos.requisitosLista} aria-label="Requisitos de la contraseña">
      {REQUISITOS_CONTRASENA.map((req) => {
        const ok = req.validar(clave);
        return (
          <li
            key={req.id}
            className={`${estilos.requisitoItem} ${ok ? estilos.requisitoCumplido : ''}`.trim()}
          >
            <Icono tipo={ok ? 'Exito' : 'Informacion'} tamano={16} />
            <span>{req.texto}</span>
          </li>
        );
      })}
      <li className={estilos.requisitoItem}>
        <Icono tipo="Informacion" tamano={16} />
        <span>Distinta de las últimas 5 contraseñas</span>
      </li>
    </ul>
  );
}
