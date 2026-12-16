# Arquitectura y fuentes

## Decisión inicial

La V0.1 usa Python 3.14, SQLite y una interfaz HTML, CSS y JavaScript en español. En este equipo se comprobó la disponibilidad de Python 3.14.6, Node.js y Git. PHP, Composer y el cliente `psql` no estaban disponibles en el PATH. Python permite usar un mismo proceso para XML, persistencia, importación por consola y API HTTP. SQLite conserva los datos en un archivo local con migraciones y copias coherentes mientras funciona la aplicación. La única dependencia instalada es la base de zonas horarias IANA `tzdata`, necesaria para `zoneinfo` en Windows.

El recopilador transforma Atom/CODICE en expedientes con importes decimales, campos de origen y referencias. El almacenamiento, la API y la interfaz tienen puntos de entrada separados. Esa división permite sustituir la persistencia por PostgreSQL o la interfaz por Angular si la implantación pasa a un entorno compartido. El servidor HTTP actual se usa en local, con rutas fijas, consultas parametrizadas, validación de `Host`, contenido renderizado como texto y una política de seguridad de contenido.

## Fuentes investigadas

| Fuente | Mecanismo y situación |
|---|---|
| PLACSP, sindicación 643 | Canal Atom de perfiles alojados en la plataforma, con paginación y ZIP históricos. Es el canal operativo en esta versión y excluye contratos menores. [Catálogo oficial](https://datos.gob.es/es/catalogo/e05250001-licitaciones-publicadas-en-los-perfiles-del-contratante-ubicados-en-la-plataforma-de-contratacion-del-sector-publico-excluyendo-los-contratos-menores) · [Feed Atom](https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/licitacionesPerfilesContratanteCompleto3.atom) |
| Ministerio de Hacienda | Catálogo de conjuntos de datos de contratación, incluidos perfiles y variantes de sindicación. Sirve de referencia para ampliar la cobertura. [Datos abiertos de Hacienda](https://www.hacienda.gob.es/es-ES/GobiernoAbierto/Datos%20Abiertos/Paginas/licitaciones_plataforma_contratacion.aspx) |
| Plataformas autonómicas | La sindicación agregada 1044 ofrece un canal separado. Cataluña también cuenta con servicios de datos abiertos. Ambos están pendientes de integración y de pruebas de deduplicación entre fuentes. [Sindicación 1044](https://datos.gob.es/es/catalogo/e05250001-licitaciones-publicadas-en-la-plataforma-mediante-mecanismos-de-agregacion-excluyendo-los-contratos-menores) · [Datos abiertos de la Generalitat](https://web.gencat.cat/ca/generalitat/dades-indicadors/dades-obertes/servei-dades-obertes) |
| TED | API pública de búsqueda `POST /v3/notices/search` y descargas de anuncios en XML. Pendiente de integración y correspondencia con los expedientes españoles. [Documentación TED](https://docs.ted.europa.eu/api/latest/search.html) |
| BOE | API pública de sumarios diarios en XML y JSON. Pendiente de integración con anuncios y ayudas vinculables a un expediente. [Documentación del BOE](https://www.boe.es/datosabiertos/api/api.php?lang=es) |
| BDNS e IDAE | Catálogo público de convocatorias y concesiones y programas de renovación energética municipal. Pendientes del radar de subvenciones. [SNPSAP](https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias) · [IDAE](https://www.idae.es/sites/default/files/documentos/ayudas_y_financiacion/PRESENTACION_DUS5000_IDAE_29102021_Web.pdf#page=41) |

## Interpretación y cobertura

- La unidad de deduplicación es el identificador Atom del expediente en el canal 643. Una versión repetida se identifica por su fecha de actualización y el hash de su contenido parseado. Una versión previa se incorpora al historial sin reemplazar la ficha más reciente. Los avisos de retirada se guardan aunque el expediente todavía no esté en la base.
- El filtro **Solo en plazo** exige que el estado de la ficha vigente sea `PUB`, que no conste una retirada posterior y que la fecha y hora publicada sean futuras. Para horas sin desfase se utiliza `Europe/Madrid`. El estado depende de la última sincronización disponible. [Especificación oficial de agregación](https://contrataciondelestado.es/wps/wcm/connect/a7a7426d-dead-48b1-8be5-fb653c0176b6/DGPE_PLACSP_EspecificacionTecnicaMecanismoAgregacion_2.4.1.pdf?MOD=AJPERES) · [Guía de licitación electrónica](https://contrataciondelestado.es/wps/wcm/connect/c6451e55-7ffc-48fa-97f4-72d7b6735a38/GuiaLicitacion_v6%2B1%2BUOE%2Bempresas.pdf?MOD=AJPERES#page=107)
- La relevancia inicial usa términos de iluminación en varias lenguas y familias CPV oficiales. Las coincidencias se muestran en la ficha. Las familias incluyen productos y trabajos de señalización o alumbrado, por lo que corresponde revisar su encaje. [Vocabulario CPV](https://eur-lex.europa.eu/legal-content/ES/TXT/?uri=CELEX%3A32008R0213)
- La ventana mostrada en el panel corresponde a las fechas de actualización de los expedientes importados. La profundidad del historial depende de las páginas descargadas y de cada sincronización. La V0.1 cubre el Atom del canal 643. La carga de los ZIP históricos y la descarga en segundo plano de pliegos quedan pendientes. [Manual de OpenPLACSP](https://contrataciondelestado.es/datosabiertos/DGPE_PLACSP_OpenPLACSP_v.2.1.pdf#page=11)
- Se indica cuándo la fecha original de publicación, el presupuesto, la ubicación o algún otro campo no están disponibles en la entrada. La aplicación conserva los avisos CODICE recibidos en la API e historial. Los CIF y otros identificadores de adjudicatarios quedan fuera de esta fase.

La [LCSP en versión consolidada](https://www.boe.es/buscar/act.php?id=BOE-A-2017-12902) es el punto de partida para el módulo jurídico posterior.

## Validación de la carga inicial

El 16/12/2026 se importaron dos páginas completas del canal 643. Los expedientes de la carga se habían actualizado entre las 13:44 y las 20:09 del 14/12/2026, en horario peninsular. El canal indicaba más páginas. La validación no incluyó el ZIP mensual.

En el expediente 496/2026 de Malpartida de Cáceres, la aplicación mostró 52.535,77 € sin IVA, 63.568,28 € con IVA y plazo de ofertas hasta el 29/12/2026 a las 23:59. Los importes se cotejaron con las páginas 1, 2 y 7 del PCAP. El plazo se comprobó en la entrada Atom, junto con el estado y el CPV. Se verificaron también la vista de expedientes en plazo y la ficha en Microsoft Edge. [Referencia oficial del expediente](https://contrataciondelestado.es/wps/poc?uri=deeplink:detalle_licitacion&idEvl=ucahrMABPiDN3k3tjedSGw%3D%3D) · [PCAP oficial](https://contrataciondelsectorpublico.gob.es/FileSystem/servlet/GetDocumentByIdServlet?cifrado=QUC1GjXXSiLkydRHJBmbpw%3D%3D&DocumentIdParam=Ni8vmjYGnY7TfhTmvCJxkCtuAvW/qPk5Ynk80aeBD/DEz8XCVAtTI8rdyhB3MzjoIvCsPaQmty5VpMKzR%2B0jaLtoVeWIA3YikwehfbsOsHtt/o8fNevwsujgRzaBbugn)
