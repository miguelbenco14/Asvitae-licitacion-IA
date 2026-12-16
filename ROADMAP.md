# Hoja de ruta

| Fase | Estado | Criterio de aceptación y dependencias |
|---|---|---|
| V0.1 · Núcleo local y recopilación | Implementado | Importar una página real de PLACSP 643, conservar versiones, evitar duplicados, consultar la API y ver los expedientes en el buscador. Requiere Python, `tzdata` y acceso HTTPS a PLACSP. |
| V0.2 · Buscador | Parcial | El buscador, la paginación, los filtros iniciales y la ficha funcionan sobre datos de la V0.1. Quedan filtros de fechas y geografía normalizada, alertas y búsquedas guardadas, reglas configurables y ampliación de fuentes. |
| V0.3 · Radar comercial | Parcial | Existe una vista de expedientes con ganador publicado. Quedan el directorio, organismos, CRM, tareas, alertas, estadísticas y sincronización periódica. |
| V0.4 · Documentación oficial | Pendiente | Verificar y descargar documentos permitidos, detectar archivos dañados o ausentes y extraer texto, tablas y páginas. Los enlaces oficiales ya se muestran. |
| V0.5 · Asistente y evaluación | Pendiente | Antes de admitir datos privados, implementar autenticación, permisos, auditoría y gestión de archivos. Comparar solvencia acreditada, generar cálculos deterministas y planes de presentación. |
| V0.6 · Catálogo y selector | Pendiente | Importar variantes con evidencias, comparar requisitos por variante y señalar los requisitos obligatorios incumplidos. |
| V0.7 · IA y MCP | Pendiente | Implementar el servidor con esquemas y permisos, y probar intercambio manual. Verificar la conectividad disponible antes de activar un proveedor. |
| V1.0 · Operación integrada | Pendiente | Completar las fases anteriores y verificar instalación, recuperación, pruebas de seguridad y todos los criterios de la primera versión del pliego. |
| V1.1 · Subvenciones | Pendiente | Integrar fuentes oficiales, distinguir convocatorias y concesiones, y vincularlas con expedientes confirmados. |
| V1.2 · Presupuestos y expedientes | Pendiente | Versionar borradores con datos acreditados. Generar Word, Excel y PDF a partir de plantillas y documentación original. |
| V2.0 · Integraciones | Pendiente | Preparar DIALux, WordPress de lectura, ERP e inventario mediante adaptadores, con pruebas específicas antes de habilitarlos. |

## Dependencias y cobertura

La importación depende de la disponibilidad y el tiempo de respuesta de la sindicación oficial. El modo muestra puede validar una instalación con transferencias más cortas. El periodo efectivamente cargado depende de la sincronización. Los archivos mensuales históricos y la cobertura interplataforma necesitan importadores adicionales y pruebas de identidad entre fuentes.
