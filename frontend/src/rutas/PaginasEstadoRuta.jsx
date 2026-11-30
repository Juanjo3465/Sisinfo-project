import { Aviso } from '../components/ui/Aviso/Aviso.jsx';
import { Boton } from '../components/ui/Boton/Boton.jsx';
import { useNavigate } from 'react-router';

export function SinPermiso({ rutaInicio = '/' }) {
  const navegar = useNavigate();
  return (
    <main style={{ padding: 'var(--espacio-24)' }}>
      <Aviso
        tipo="Atencion"
        titulo="No tienes permiso para ver esta pantalla"
        detalle="Solicita el acceso al líder de tu área o a Administración TI (extensión 2200)."
      />
      <div style={{ marginTop: 'var(--espacio-16)' }}>
        <Boton tipo="Primario" texto="Volver al inicio" alHacerClic={() => navegar(rutaInicio)} />
      </div>
    </main>
  );
}

export function NoEncontrado({ rutaInicio = '/' }) {
  const navegar = useNavigate();
  return (
    <main style={{ padding: 'var(--espacio-24)' }}>
      <h1 className="texto-display-l">Página no encontrada</h1>
      <p className="texto-cuerpo">
        La ruta que buscas no existe o no está disponible para tu sesión.
      </p>
      <Boton tipo="Primario" texto="Ir al inicio" alHacerClic={() => navegar(rutaInicio)} />
    </main>
  );
}
