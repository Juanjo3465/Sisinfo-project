# ADR 015 · `reportes` sube al nivel 8, encima de `liquidacion`

- **Estado:** Propuesta (acordada con quien supervisa P11 como D1; falta la aprobación del senior para aplicarla en `backend/.importlinter`)
- **Fecha:** 8 dic 2026
- **Decidido por:** Quien supervisa P11 (D1 de la [guía P11](../guias/paquetes/p11-reportes-y-exportacion.md))
- **Fuente:** [LT 5.1], `backend/.importlinter` (contrato `niveles`), [ADR 006](006-modulos-por-niveles.md), guía P11 §2.1 y §7.2.

## Contexto

[LT 5.1] pone `liquidacion` y `reportes` en el mismo nivel 7 (`sgda.modulos.liquidacion | sgda.modulos.reportes`), y el contrato `niveles` prohíbe que dos módulos del mismo nivel se importen. Pero Consumo y Presupuesto de P11 necesitan los totales de `liquidacion` (lo servido por día, las liquidaciones final y provisional de cada periodo).

## Decisión

`reportes` pasa a un nivel 8 propio, encima de `liquidacion`:

```ini
layers =
    sgda.modulos.reportes
    sgda.modulos.liquidacion
    sgda.modulos.cierre
    …
```

`reportes` es solo lectura y salida (reportes, fotos y exportaciones); ningún módulo lo importa, y `liquidacion` no lo necesita. Mientras P10 no esté en `main`, `reportes` lee `liquidacion` a través de `reportes/puertos.py` (`PuertoLiquidacion`).

## Opciones descartadas

- **Dejar los dos en el nivel 7 y pasar los datos por un gancho registrado por `liquidacion`:** funciona, pero invierte la dependencia para algo que es una simple lectura y obliga a P10 a conocer lo que P11 consume.
- **Que `liquidacion` calcule Consumo y Presupuesto:** mezcla el motor de liquidación con reportes de gestión y duplica la exportación.

## Consecuencias

- `reportes` puede importar el servicio público de `liquidacion` (y de todos los niveles inferiores).
- Nadie puede importar `reportes`. Los `…/exportar` de las listas de [API 16] se montan en `reportes/api.py`; las exportaciones propias de P10 (`/liquidacion/exportar`, `/periodos/{id}/liquidacion/exportar`) siguen siendo de P10 (D6 de P11).
- El cambio en `backend/.importlinter` se hace al final de la T1 de P11, cuando el senior lo apruebe.
