# ASVITAE Licitaciones IA

Aplicación local para consultar expedientes de contratación pública y adjudicaciones relacionados con el alumbrado. La V0.1 importa el canal oficial 643 de PLACSP y conserva los expedientes, sus versiones y los avisos de retirada en SQLite. El buscador funciona sin servicios de IA.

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
- **Adjudicaciones** muestra los expedientes cuyo XML identifica a algún ganador. Consulta la ficha para ver la empresa, los lotes e importes disponibles.
- Cada ficha incluye el enlace a PLACSP, las referencias a documentos, los motivos de coincidencia con iluminación y el historial capturado. Contrasta los datos vigentes en la ficha oficial antes de actuar.

## Copia de seguridad y pruebas

```powershell
.\.venv\Scripts\python.exe -m backend backup data/backups/asvitae-2026-12-16.sqlite3
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

Para verificar también el expediente oficial de la carga inicial, configura `$env:ASVITAE_VERIFY_PLACSP='data/asvitae.sqlite3'` antes de ejecutar las pruebas.

La copia SQLite se puede abrir con `--db data/backups/asvitae-2026-12-16.sqlite3 serve`. La base de trabajo predeterminada es `data/asvitae.sqlite3`. Esta versión sirve datos procedentes del canal público en `127.0.0.1`. La gestión de usuarios y la carga de documentación privada están previstas antes de introducir datos empresariales.

Consulta la [arquitectura y las fuentes](docs/arquitectura-y-fuentes.md), la [hoja de ruta](ROADMAP.md) y el [registro de cambios](CHANGELOG.md).
