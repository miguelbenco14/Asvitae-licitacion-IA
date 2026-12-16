# Futuro alojamiento en cPanel

El desarrollo y las pruebas funcionan en local. Cuando se programe el despliegue, conviene identificar el proveedor y el plan antes de elegir las adaptaciones.

| Capacidad que confirmar | Implicación para la aplicación |
|---|---|
| Application Manager con Passenger y versión de Python disponible | La opción permite desplegar aplicaciones Python WSGI si el proveedor la ha habilitado. El punto de entrada local se deberá adaptar para este servidor. [Guía de Python WSGI](https://docs.cpanel.net/knowledge-base/web-services/how-to-install-a-python-wsgi-application/) |
| Motores de base de datos habilitados | Se creará una base y una cuenta de acceso específicas para Licitaciones IA. PostgreSQL es una opción si está disponible. Si el proveedor ofrece MySQL o MariaDB, habrá que adaptar SQL y migraciones y verificar la transferencia de datos. [PostgreSQL en cPanel](https://docs.cpanel.net/cpanel/databases/postgresql-databases/) · [Asistente de bases de datos](https://docs.cpanel.net/cpanel/databases/database-wizard/) |
| Cron, límites de ejecución y acceso HTTP saliente | La importación de PLACSP podrá programarse si el plan permite ejecutar el proceso y descargar sus páginas. Las pruebas deben confirmar los tiempos y el comportamiento ante solapamientos. [Tareas cron en cPanel](https://docs.cpanel.net/cpanel/advanced/cron-jobs/) |

Para un uso compartido también serán necesarios HTTPS, autenticación, permisos, almacenamiento fuera del directorio público y una restauración de copia probada. El repositorio de código y la base de datos tienen ciclos de actualización independientes. La tarea de importación seguirá ejecutándose fuera de las peticiones del buscador.
