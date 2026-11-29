---
name: documentacion
description: Documentación ágil del MVP del SGDA (gestor de dietas del Hospital Militar Central). Úsalo cuando haya que crear o actualizar documentación técnica del proyecto —README, arquitectura, requisitos, API o registro de sprint en docs/— al cerrar una tarea o sprint, al documentar un endpoint o una decisión, o cuando el usuario pida "documentar" algo del SGDA. Impone Markdown dentro de docs/, datos solo sintéticos (Ley 1581 de 2012) y estados Implementado/Aprobado/Pendiente.
---

# Skill: documentación ágil del gestor de dietas

## Propósito

Documentar de forma rápida, clara y suficiente el MVP de un gestor de dietas
para el área de hotelería de un hospital público. La documentación debe ayudar
a mantener y operar el software sin convertirse en un proyecto paralelo.

La IA debe documentar lo que encuentre en el código y en las pruebas. No debe
presentar suposiciones como decisiones aprobadas. Si falta información, debe
marcarla como `Pendiente` y continuar con el alcance verificable.

## Reglas no negociables

1. Toda documentación técnica debe estar en archivos Markdown (`.md`) dentro
   de `docs/`.
2. La documentación se actualiza sprint a sprint, siguiendo el ciclo básico de
   ISO/IEC 29110: planificar, ejecutar, revisar y cerrar.
3. Toda API HTTP debe documentarse con OpenAPI o, si todavía no existe un
   archivo OpenAPI, con una descripción Markdown coherente que pueda convertirse
   posteriormente en OpenAPI.
4. Está absolutamente prohibido usar, sugerir, reconstruir o inventar datos
   reales de pacientes, conforme a la Ley 1581 de 2012.
5. Los ejemplos, pruebas y cargas útiles deben usar únicamente datos sintéticos.
6. No incluir secretos, credenciales, tokens, datos de producción, historias
   clínicas ni información que permita identificar a una persona.

Si aparece un dato potencialmente real, detener su incorporación, no repetirlo
en la documentación y solicitar su reemplazo por un valor sintético.

## Alcance documental mínimo del MVP

Mantener solo estos documentos, creándolos cuando sean necesarios:

```text
docs/
├── README.md
├── arquitectura.md
├── requisitos.md
├── api.md                  # Solo si existe una API
└── sprints/
    └── sprint-<numero>.md
```

No crear documentos vacíos ni separar información en archivos pequeños sin una
necesidad concreta. Puede añadirse un documento específico cuando facilite el
mantenimiento, pero debe evitarse duplicar información.

## Qué documentar

### 1. `docs/README.md`

Usarlo como índice breve. Debe enlazar los documentos vigentes y explicar en
una frase el propósito del sistema.

### 2. `docs/arquitectura.md`

Describir únicamente la arquitectura que exista o esté aprobada:

- módulos principales y responsabilidad de cada uno;
- flujo general de datos;
- persistencia y dependencias relevantes;
- integraciones externas;
- decisiones técnicas importantes, indicando si están `Implementadas`,
  `Aprobadas` o `Pendientes`.

Un diagrama sencillo en Mermaid puede usarse si mejora la comprensión, pero no
es obligatorio.

### 3. `docs/requisitos.md`

Registrar requisitos e historias de usuario de forma compacta, aplicando los
principios de ISO/IEC/IEEE 29148: claridad, necesidad, verificabilidad y
trazabilidad.

Para cada requisito o historia, usar como mínimo:

| ID | Requisito o historia | Criterio de aceptación | Estado |
|---|---|---|---|
| RF-001 | Como [rol], quiero [capacidad], para [beneficio] | Dado / Cuando / Entonces | Pendiente |

Usar identificadores estables (`RF-###`, `RNF-###`). Añadir reglas de negocio,
riesgos o referencias al código solo cuando aporten valor. No repetir el código
en la documentación.

Los requisitos no funcionales deben vincularse, cuando aplique, con atributos
de ISO/IEC 25010 como seguridad, fiabilidad, mantenibilidad, compatibilidad o
desempeño. No inventar métricas: si el equipo no ha definido un umbral,
registrarlo como `Pendiente`.

### 4. `docs/api.md`

Para cada endpoint documentar lo esencial:

- método y ruta;
- propósito;
- autenticación o autorización, si aplica;
- parámetros y cuerpo de solicitud;
- respuesta exitosa;
- errores principales;
- ejemplo sintético de solicitud y respuesta.

Si existe un contrato OpenAPI en el repositorio, enlazarlo y evitar duplicarlo.
La documentación Markdown debe mantenerse alineada con ese contrato.

Ejemplo válido:

```json
{
  "paciente_id": "PAC-SINT-0001",
  "dieta": "Dieta blanda"
}
```

El identificador y los valores son ficticios. Nunca copiar ejemplos desde
producción, tickets, correos, capturas o bases de datos.

### 5. `docs/sprints/sprint-<numero>.md`

Crear un registro corto por sprint con esta información:

- objetivo del sprint;
- funcionalidades o requisitos documentados;
- cambios técnicos relevantes;
- pruebas ejecutadas o pendientes;
- riesgos, decisiones y deuda documental;
- siguiente acción recomendada.

No es necesario escribir un informe extenso. Si no hubo cambios en una
categoría, indicarlo como `Sin cambios`.

## Flujo rápido por sprint basado en ISO/IEC 29110

1. **Planificar:** identificar qué funcionalidad del sprint se documentará y
   qué evidencia se necesita.
2. **Ejecutar:** documentar requisitos, arquitectura o API mientras se
   implementa la funcionalidad.
3. **Revisar:** contrastar la documentación con el código, las pruebas y el
   contrato OpenAPI, si existe.
4. **Cerrar:** actualizar el registro del sprint, anotar pendientes y enlazar
   los documentos desde `docs/README.md` cuando corresponda.

La documentación puede evolucionar de `Pendiente` a `Implementado` sin
reescribirse. Priorizar primero las funcionalidades que entren en el MVP.

## Control mínimo de calidad y privacidad

Antes de entregar cambios, la IA debe comprobar:

- los archivos están dentro de `docs/` y usan extensión `.md`;
- cada afirmación importante tiene respaldo en código, pruebas o una decisión
  explícita;
- los endpoints documentados coinciden con la implementación y OpenAPI;
- los requisitos tienen criterios de aceptación comprensibles;
- los ejemplos contienen únicamente datos sintéticos;
- no hay datos reales de pacientes, secretos ni credenciales;
- los enlaces internos funcionan;
- los pendientes y riesgos están visibles, sin bloquear la entrega por
  documentación no disponible.

## Estilo

Escribir en español técnico, con frases breves y enfoque operativo. Preferir
listas y tablas pequeñas. Evitar burocracia, duplicación y plantillas
innecesarias. Diferenciar siempre:

- `Implementado`: existe en el código y/o pruebas.
- `Aprobado`: existe una decisión o requisito validado.
- `Pendiente`: falta implementación, evidencia o validación.

La prioridad para el MVP es, en este orden:

1. privacidad y seguridad;
2. comportamiento funcional y contratos de API;
3. trazabilidad básica de requisitos;
4. arquitectura suficiente para mantener el sistema;
5. mejoras documentales no esenciales.
