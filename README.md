# ASVITAE Licitaciones IA

Aplicación local para consultar expedientes de contratación pública y adjudicaciones relacionados con el alumbrado. Importa el canal oficial 643 de PLACSP y conserva en SQLite los expedientes, su historial, las búsquedas guardadas y las alertas. El buscador funciona sin servicios de IA.

## Abrir en Windows

Desde PowerShell, en la carpeta del proyecto. Si ya existe el entorno virtual configurado, empieza por el último comando.

```powershell
py -3.14 -m venv --without-pip .venv
py -3.14 -m pip --python .venv/Scripts/python.exe install --only-binary=:all: --require-hashes -r requirements.txt
.\.venv\Scripts\python.exe -m backend serve
```

Abre [ASVITAE Licitaciones IA](http://127.0.0.1:8765). Para detener el servidor, pulsa **Ctrl+C** en la terminal. Si el puerto está ocupado, usa `serve --port 8766` y la dirección que aparece en la consola.

## Importar y consultar

En otra terminal, desde la misma carpeta.

```powershell
.\.venv\Scripts\python.exe -m backend import --pages 3
.\.venv\Scripts\python.exe -m backend status
```

Puedes empezar con `--pages 1` o usar `--sample 120` para leer las primeras 120 entradas completas sin esperar a descargar toda la página. Cada ejecución comienza en la página más reciente que sirve PLACSP. La importación guarda cada página completa de forma transaccional. En modo muestra guarda el tramo leído y marca su alcance. Una descarga completa puede tardar varios minutos dependiendo de la respuesta de la plataforma. **Actualizar vista** vuelve a consultar la base local.

- **Licitaciones** abre el buscador. Usa **Solo en plazo** para incluir expedientes publicados con fecha y hora futuras según la última versión capturada. Los plazos sin una hora interpretable quedan fuera de ese filtro.
- **Filtros avanzados** permite seleccionar fechas de anuncio y de plazo, provincia, comunidad autónoma, familia de producto y relevancia. La fecha de anuncio corresponde al primer aviso de licitación disponible en el expediente importado. Las familias se asignan por coincidencias de texto y CPV.
- **Guardar filtros actuales** conserva la búsqueda y permite elegir qué cambios generan alertas. **Editar seleccionada** aplica los filtros actuales, el nombre y los tipos de alerta a la búsqueda seleccionada. La bandeja **Alertas** recibe cambios de sincronizaciones posteriores al guardado. **Actualizar vista** consulta las notificaciones que ya están en la base.
- **Adjudicaciones** muestra los expedientes cuyo XML identifica a algún ganador. Consulta la ficha para ver la empresa, los lotes e importes disponibles.
- **Empresas** y **Organismos** agrupan expedientes por el nombre publicado y enlazan con sus fichas. El directorio muestra el importe acumulado sin IVA de los resultados con cuantía disponible en euros.
- **Oportunidades** muestra adjudicaciones con una familia de producto asociada. Es una primera selección para revisión comercial basada en indicios del expediente.
- Desde una ficha puedes guardar una oportunidad de participación directa o de suministro a un adjudicatario publicado. En **Seguimiento** puedes asignar responsable, registrar cambios de estado y notas, fijar fechas y completar o reabrir tareas. Una oportunidad por expediente y tipo de participación, o por expediente y adjudicatario para suministro, conserva su historial aunque la vuelvas a abrir desde el radar.
- **Estadísticas** muestra expedientes por mes de anuncio y comunidad, con presupuestos sin IVA disponibles en euros. Cada expediente cuenta una vez según su versión vigente en la base.
- Cada ficha incluye el enlace a PLACSP, las referencias a documentos, los motivos de coincidencia con iluminación y el historial capturado. Contrasta los datos vigentes en la ficha oficial antes de actuar.

## Copia de seguridad y pruebas

```powershell
.\.venv\Scripts\python.exe -m backend backup data/backups/asvitae-2026-12-16.sqlite3
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Para verificar también el expediente oficial de la carga inicial, configura `$env:ASVITAE_VERIFY_PLACSP='data/asvitae.sqlite3'` antes de ejecutar las pruebas.

La copia SQLite se puede abrir con `--db data/backups/asvitae-2026-12-16.sqlite3 serve`. La base de trabajo predeterminada es `data/asvitae.sqlite3`. La aplicación y el seguimiento comercial están disponibles en `127.0.0.1` para uso local. La gestión de usuarios, los permisos y la carga de documentación privada están previstos antes del uso compartido.

Consulta la [arquitectura y las fuentes](docs/arquitectura-y-fuentes.md), las [condiciones para un futuro despliegue en cPanel](docs/cpanel.md), la [hoja de ruta](ROADMAP.md) y el [registro de cambios](CHANGELOG.md).
