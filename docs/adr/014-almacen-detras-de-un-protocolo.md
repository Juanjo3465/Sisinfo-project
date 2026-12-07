# ADR 014 · El almacén de objetos detrás de un protocolo (`archivos.almacenamiento`)

- **Estado:** Aceptada
- **Fecha:** 5 dic 2026
- **Decidido por:** Solicitado por quien supervisa B2 durante T4; implementado en el paquete B2
- **Fuente:** `backend/sgda/modulos/archivos/almacenamiento.py`, `.importlinter` (contrato `boto3-solo-archivos`), [ADR 003](003-archivos-en-minio.md), [ADR 007](007-almacenamiento-objetos.md).

## Contexto

Solo el módulo `archivos` puede importar `boto3` (contrato `boto3-solo-archivos`, que cuenta también las **cadenas indirectas**). Al subir `cargas.servicio` a `archivos.servicio`, la cadena `cargas.servicio → archivos.servicio → archivos.s3 → boto3` rompía el contrato aunque `cargas` nunca tocara S3.

## Decisión

`archivos.servicio` y `archivos.depuracion` dependen de un **protocolo** (`Almacen`, en `archivos/almacenamiento.py`, sin `boto3`) y lo obtienen con `almacenamiento.almacen()`. El adaptador concreto (`s3.ALMACEN`) se registra desde `archivos/manejadores.py`, que la web y el trabajador importan al arrancar. Las excepciones (`AlmacenamientoNoDisponible`, `ObjetoNoEncontrado`) viven en `almacenamiento.py`; `s3.py` las reexporta.

## Opciones descartadas

- **`allow_indirect_imports = true` en el contrato:** apaga la protección justo donde más importa (una dependencia nueva a `boto3` desde otro módulo pasaría sin aviso).
- **Importar `s3` de forma perezosa dentro de las funciones:** esconde la dependencia del análisis estático en vez de quitarla.

## Consecuencias

- No hay cadena estática de `archivos.servicio` a `boto3`: el contrato se cumple sin excepciones.
- Si nadie registra un almacén, `almacen()` lanza `RuntimeError` con un mensaje que dice qué falta. Las pruebas de integración lo registran en el fixture `almacen_s3`.
- Cambiar de servidor S3 o simular el almacén en pruebas no toca el servicio.
