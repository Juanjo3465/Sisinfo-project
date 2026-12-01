import { useNavigate } from 'react-router';
import { Aviso } from '../components/ui/Aviso/Aviso.jsx';
import { Boton } from '../components/ui/Boton/Boton.jsx';
import estilos from './Rutas.module.css';

export function SinPermiso({ rutaInicio = '/' }) {
  const navegar = useNavigate();
  return (
    <main className={estilos.contenedor}>
      <Aviso
        tipo="Atencion"
        titulo="No tienes permiso para ver esta pantalla"
        detalle="Solicita el acceso al líder de tu área o a Administración TI (extensión 2200)."
      />
      <div className={estilos.espacioSuperior}>
        <Boton tipo="Primario" texto="Volver al inicio" alHacerClic={() => navegar(rutaInicio)} />
      </div>
    </main>
  );
}

export function NoEncontrado({ rutaInicio = '/' }) {
  const navegar = useNavigate();
  return (
    <main className={estilos.contenedor}>
      <h1 className="texto-display-l">Página no encontrada</h1>
      <p className="texto-cuerpo">
        La ruta que buscas no existe o no está disponible para tu sesión.
      </p>
      <Boton tipo="Primario" texto="Ir al inicio" alHacerClic={() => navegar(rutaInicio)} />
    </main>
  );
}
