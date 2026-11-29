# ADR 004 · Cola de trabajos y eventos en MySQL con un proceso trabajador

- **Estado:** Aceptada
- **Fecha:** 29 nov 2026
- **Fuente:** `docs/decisiones-tecnicas.md` (sección «Eventos y trabajos»); lineamientos técnicos, secciones 6 y 8.

## Contexto

Varias tareas tardan más de lo que debe durar una petición: validar y aplicar cargas grandes, el cruce del cierre, la liquidación y las exportaciones grandes. **Ninguna petición debe hacer trabajo pesado** (RNF-17 se mide de la subida al resultado) y el usuario quiere ver el avance. También hay efectos que pueden esperar unos segundos (crear novedades, recalcular la liquidación). Montar Redis o un broker aparte añade un componente más que TI del hospital tendría que operar y respaldar.

## Decisión

**Cola de trabajos y eventos como tablas en MySQL**, procesadas por un **proceso trabajador** dedicado. Sin Redis ni Celery.

- El trabajador es el **mismo código e imagen del backend**, con otro punto de entrada (`python -m sgda.trabajador`) y **sin servidor HTTP**. Lo arranca y reinicia Docker Compose (`restart: unless-stopped`).
- Los trabajadores Uvicorn **solo encolan** (insertan una fila); **solo el proceso trabajador ejecuta**.
- Se toma un trabajo con `SELECT … FOR UPDATE SKIP LOCKED`: dos trabajadores nunca toman el mismo y ninguno espera. También se retoman los trabajos cuyo **préstamo** venció (su trabajador murió).
- **Préstamo** corto (~2 min), renovado mientras avanza con un `UPDATE` condicionado a seguir siendo el dueño; si no actualiza ninguna fila, perdió el trabajo y se detiene. Reintentos con espera creciente, máximo de intentos y estado `fallido`.
- Todo trabajo es **reiniciable desde cero sin efecto doble** o **reanudable con punto de control** guardado en la misma transacción que su lote.
- **Eventos** en la misma tabla/estilo: nombre en pasado, solo identificadores, manejadores **idempotentes**, guardados en la **misma transacción** que los causó (si se revierte, el evento también).
- **Tres mecanismos de comunicación** según lo que el usuario necesita en el momento: llamada síncrona (resultado inmediato o atomicidad), evento asíncrono (efectos que pueden esperar) y trabajo en segundo plano (tareas pesadas con avance visible).
- **Tareas programadas** las corre el mismo trabajador: versiones definitivas al corte, franjas terminadas, cierre automático de periodos, vigilancia de transacciones y depuración de tablas técnicas.
- Latido del trabajador en la base; `GET /api/v1/salud` revisa latido, pendientes y antigüedad del más viejo (alerta de RNF-16).

## Opciones descartadas

- **Redis + Celery (o RQ):** un componente de infraestructura más que operar, respaldar y asegurar, con su propia fuente de verdad. La escala del MVP no lo justifica y MySQL ya da atomicidad con `SKIP LOCKED`.
- **Ejecutar el trabajo dentro del proceso web (hilos/`BackgroundTasks`):** rompería «ninguna petición hace trabajo pesado», no sobrevive a reinicios ni reparte entre procesos, y acopla la vida del trabajo a la de la petición.
- **Un broker de mensajes externo (RabbitMQ/Kafka):** sobredimensionado; además los eventos deben ser transaccionales con los datos que los causan, lo que es natural con una tabla en la misma BD.

## Consecuencias

- Eventos y trabajos son **transaccionales con el dato de negocio**: nunca se pierden ni se emiten por una operación que se revirtió.
- Al reusar la imagen del backend, el trabajador comparte modelos, servicios y migraciones; se despliega como un servicio más de Docker Compose.
- `main.py` y `trabajador.py` importan los `manejadores.py`, `lector.py` y `resumen.py` de cada módulo para que queden registrados ([ADR 006](006-modulos-por-niveles.md), registro en vez de importación).
- Las tareas largas usan **bloqueo lógico** (estado «cerrando»/«aplicando» con dueño y vencimiento) en vez de retener `FOR UPDATE`.
