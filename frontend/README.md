# Frontend · SGDA

Base en React + Vite (JavaScript), TanStack Query, React Router y CSS Modules sobre los tokens de Figma (`src/tokens/tokens.css`).

## Comandos principales

```bash
npm run dev           # Servidor de desarrollo con proxy /api
npm run build         # Build de producción en dist/ (con hash en /assets/)
npm run lint          # ESLint (prohíbe fetch fuera de src/api, dangerouslySetInnerHTML, etc.)
npm run format:check  # Prettier
npm test              # Vitest + Testing Library + MSW (incluye auditoría axe-core)
npm run tokens        # Regenera src/tokens/tokens.css desde src/tokens/figma-tokens.json
```

Puntos de corte de referencia: móvil hasta `767px` (diseño `390px`), escritorio desde `1024px` (diseño `1440px`). En desarrollo, `/_componentes` muestra los 20 componentes y piezas de soporte. Para usar MSW en navegador durante desarrollo sin backend: `VITE_USAR_MSW=true npm run dev`.

---

## 1. Armar una pantalla con `Pantalla`, migas y estados

```jsx
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/cliente.js';
import { useSesion } from '../../api/sesion.jsx';
import { Pantalla } from '../../components/layout/index.js';
import { Seccion, useEstadoDeConsulta } from '../../components/ui/index.js';
import { Campana } from '../inicio/index.js';
import { obtenerMenuRol } from '../../rutas/menus.js';

export function MiPantalla() {
  const { usuario, puede } = useSesion();
  const menu = obtenerMenuRol(usuario.rol_base, puede);

  const consulta = useQuery({
    queryKey: ['peticiones', 'lista', { franja: 'almuerzo' }],
    queryFn: () => api('/peticiones?franja=almuerzo'),
  });

  const estado = useEstadoDeConsulta(consulta);

  return (
    <Pantalla
      sesion={`${menu.nombreRol} · ${usuario.nombre}`}
      rolBase={usuario.rol_base}
      menu={menu}
      rutaActual="/enfermeria/peticiones"
      horario="Oculto"
      migas={[{ texto: 'Inicio', a: menu.inicio }, { texto: 'Peticiones extra' }]}
      titulo="Peticiones extra"
      slotCampana={<Campana rolBase={usuario.rol_base} />}
    >
      {!estado.listo ? (
        estado.elemento
      ) : (
        <Seccion titulo="Solicitudes de hoy">
          <p className="texto-cuerpo">Total: {consulta.data.elementos.length}</p>
        </Seccion>
      )}
    </Pantalla>
  );
}
```

---

## 2. Consultar, guardar, idempotencia, 409, diálogos y `SalirSinGuardar`

- **Peticiones:** usar siempre `api()` de `src/api/cliente.js` (antepone `/api/v1`, agrega `X-CSRF-Token`, emite `401`, lanza `ErrorApi`).
- **Errores de red:** `error.esRed === true` (`estado: 0`, mensaje estándar `"No se pudo guardar · tus datos siguen aquí"`).
- **Trabajos en segundo plano (`202`):** `useTrabajo(trabajoId)` consulta cada 2,5 s hasta `terminado` o `fallido`.
- **Errores por campo (`400`):** `erroresDeCampo(error, refsCampos)` devuelve `{ campos, resumen }` y enfoca el primer campo con error.
- **Confirmación 409 (`requiere_confirmacion`) + `DialogoConfirmacion`:**

```jsx
import { useState } from 'react';
import { api } from '../../api/cliente.js';
import { useAccionConConfirmacion } from '../../api/ayudas.js';
import { SalirSinGuardar } from '../../components/layout/index.js';
import {
  Boton,
  DialogoConfirmacion,
  useDialogos,
  useNotificaciones,
} from '../../components/ui/index.js';

export function FormularioConConfirmacion() {
  const [hayCambios, setHayCambios] = useState(false);
  const { notificar } = useNotificaciones();
  const { confirmar } = useDialogos();

  const accion = useAccionConConfirmacion((datos, { claveIdempotencia, confirmar: forzar }) =>
    api('/programacion/publicar', {
      metodo: 'POST',
      cuerpo: { ...datos, confirmar: forzar },
      claveIdempotencia,
    })
  );

  const alEliminarBorrador = async () => {
    const ok = await confirmar({
      titulo: '¿Eliminar borrador?',
      mensaje: 'Esta acción no se puede deshacer.',
      textoConfirmar: 'Sí, eliminar',
      tipoConfirmar: 'Alerta',
    });
    if (ok) notificar({ mensaje: 'Borrador eliminado' });
  };

  return (
    <>
      <SalirSinGuardar hayCambios={hayCambios} />
      <Boton tipo="Primario" texto="Publicar" alHacerClic={() => accion.lanzar({ franja: 12 })} />
      <Boton tipo="Alerta" texto="Eliminar" alHacerClic={alEliminarBorrador} />
      <DialogoConfirmacion
        abierto={Boolean(accion.confirmacionPendiente)}
        titulo="Confirmar publicación"
        mensaje={accion.confirmacionPendiente?.mensaje ?? ''}
        textoConfirmar="Sí, publicar"
        alCancelar={accion.cancelar}
        alConfirmar={async () => {
          await accion.confirmar();
          setHayCambios(false);
          notificar({ mensaje: 'Programación publicada' });
        }}
      />
    </>
  );
}
```

---

## 3. Permisos, rutas, menús y pruebas con MSW

- **Permisos:** usar `<ConPermiso codigo="dietas.cancelar">…</ConPermiso>` o `puede('dietas.cancelar')` de `src/api/sesion.jsx`. Nunca consultar el nombre del rol.
- **Rutas y menús:** registrar los ítems del rol en `src/rutas/menus.js` y sus rutas en `src/rutas/rutasPorRol.js` (o en `RutasSgda.jsx` al reemplazar la pantalla provisional).
- **MSW y prueba mínima en Vitest:** cada módulo agrega sus manejadores en `src/features/<modulo>/simulacion.js` y los usa con `servidor.use(...)`:

```jsx
import { render, screen } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router';
import { http, HttpResponse } from 'msw';
import { servidor } from '../../pruebas/servidor.js';

it('renderiza la pantalla con datos simulados', async () => {
  servidor.use(http.get('/api/v1/peticiones', () => HttpResponse.json({ elementos: [] })));
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });

  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/enfermeria/peticiones']}>
        <MiPantalla />
      </MemoryRouter>
    </QueryClientProvider>
  );

  expect(await screen.findByText('Sin registros')).toBeInTheDocument();
});
```

---

## 4. Cómo pedir un componente nuevo a F1

`src/components/ui/`, `src/components/layout/` y `src/rutas/` son propiedad de F1. Si un paquete necesita un componente o variante nueva:

1. Verificar que no exista en `/_componentes` ni en la página `02 · Sistema de diseño v3` de Figma.
2. Abrir un pull request o solicitud hacia `paquete/f1` indicando la pantalla, el nodo de Figma y la firma propuesta.
