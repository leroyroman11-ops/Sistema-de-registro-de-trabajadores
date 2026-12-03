# Software para registro de trabajadores

Aplicativo académico sin frameworks. El navegador muestra una interfaz HTML, CSS y JavaScript. Un servidor Python 3.12 atiende las solicitudes y se conecta a MySQL 8.4 mediante MySQL Connector/Python. El iniciador configura una instancia de MySQL en el perfil de Windows y abre el navegador al terminar.

## Inicio de sesión para evaluación

- Usuario: `evaluador`
- Contraseña: `RegistroDemo2026!`

La sesión se valida en el servidor y caduca a las ocho horas, al cerrar sesión o al reiniciar el proceso. Las rutas de datos, reportes, edición, eliminación y archivos personales requieren una sesión. La ruta de estado se usa para comprobar el arranque y devuelve el indicador de disponibilidad. El servicio se publica únicamente en el equipo local.

Para definir otras credenciales de evaluación, detenga el programa y cree el archivo `acceso.json` en `%LOCALAPPDATA%\RegistroTrabajadores`. Use este formato y cambie ambos valores al guardarlo.

```json
{"usuario": "mi_usuario", "clave": "mi_contraseña"}
```

## Inicio en Windows

1. Extraiga el ZIP completo en una carpeta con permiso de escritura.
2. Abra **RegistroTrabajadores.exe** con doble clic. La primera apertura descarga alrededor de 268 MB de MySQL e instala la base de ejemplo. Si Windows solicita permiso para instalar el componente Microsoft Visual C++ x64, acéptelo.
3. Espere a que se abra el navegador. Si lo necesita, ingrese manualmente a [http://127.0.0.1:8766/](http://127.0.0.1:8766/).
4. Abra `Detener.cmd` para cerrar el servidor local y MySQL de forma ordenada. Abra `Verificar.cmd` con el programa en ejecución para comprobar las operaciones y los doce reportes.

El paquete es para Windows 10 u 11 de 64 bits (x64). Incluye Python 3.12.10 y MySQL Connector/Python 9.2.0. El primer arranque descarga la versión 8.4.13 de MySQL Community Server desde Oracle y comprueba su SHA-256. Para preparar equipos sin Internet, coloque el [ZIP oficial de MySQL](https://cdn.mysql.com/archives/mysql-8.4/mysql-8.4.13-winx64.zip) junto al ejecutable y asegúrese de que [Microsoft Visual C++ Redistributable x64](https://aka.ms/vc14/vc_redist.x64.exe) esté instalado. Las siguientes aperturas reutilizan los componentes locales.

Los registros se guardan en `%LOCALAPPDATA%\RegistroTrabajadores\datos`. Al actualizar la carpeta del programa, use el mismo perfil de Windows para conservarlos. La aplicación y su instancia de MySQL escuchan en `127.0.0.1`. Si una instalación anterior ocupa el puerto 8766, ciérrela con su propio iniciador antes de abrir esta versión. Consulte `aplicacion.log` y `mysql.log` en `%LOCALAPPDATA%\RegistroTrabajadores` si el inicio falla.

## Registros de la instalación anterior

La primera apertura prepara una base local propia. Si ya tiene registros que desea conservar, exporte la base `registro_trabajadores` anterior con MySQL 8.4 y guarde el volcado como `copia_registro.sql` junto a `RegistroTrabajadores.exe`, antes de abrirlo por primera vez. El archivo debe incluir la estructura, los datos, los procedimientos almacenados, los triggers y la tabla `instalacion_registro`. Mantenga la instalación anterior hasta comprobar sus registros en la nueva. Si la base local ya se creó, guardará sus registros actuales y omitirá el volcado.

## Código fuente y flujo de operaciones

| Ruta | Función |
|---|---|
| `app/index.html`, `app/styles.css` | Estructura visual, formularios y estilo de los módulos. |
| `app/app.js` | Manejo de la API, formularios de catálogos, inducción y reportes. |
| `app/registro.js` | Registro por pasos, directorio, búsqueda y panel de indicadores. |
| `app/main.py` | Rutas HTTP, validación de entrada, procedimientos de escritura y manejo de transacciones. |
| `app/login.html`, `app/login.css` y `app/login.js` | Interfaz de acceso, validación del formulario y envío de credenciales. |
| `app/sesiones.py` | Verificación de credenciales, emisión y revocación de sesiones, caducidad y límite de intentos. |
| `app/requirements.txt` | Versión del conector de MySQL incluido en el paquete. |
| `app/conexion.py` | Apertura de una conexión MySQL con las credenciales del entorno. |
| `app/reportes.py` | SQL de los doce reportes, parámetros de fecha y conversión a filas para la interfaz. |
| `app/verificar.py` | Prueba de integración de alta, modificación, validación y eliminación de un trabajador, auditoría y ejecución de reportes. Revierte sus datos de prueba. |
| `sql/01_crear_bd.sql`, `sql/02_insertar_datos.sql` | Tablas, claves y datos de ejemplo. |
| `sql/04_procedimientos.sql`, `sql/06_procedimientos_complementarios.sql` | Listado y operaciones de escritura, incluidas la cabecera y los documentos de inducción. |
| `sql/05_triggers.sql` | Reglas de negocio y bitácora. |
| `sql/07_instalacion.sql` | Marcador final de instalación que consulta el control de salud. |
| `inicio/` | Arranque local, preparación de MySQL y fuente del iniciador de Windows. |
| `runtime/` | Python integrado y conector local de MySQL. |

Las rutas de lectura consultan MySQL y devuelven JSON. Las rutas de escritura invocan procedimientos almacenados con parámetros. MySQL dispara las validaciones y las operaciones de auditoría. El servidor confirma la transacción al completar la operación. El guardado de una inducción incluye cabecera y detalles en una sola transacción.

En una instalación nueva, el iniciador carga los SQL individuales en el orden 01, 02, 04, 05, 06 y 07. El archivo 03 reúne consultas de referencia. El catálogo que se ejecuta en la aplicación está definido en `app/reportes.py`. También se entrega un script consolidado para revisión y ejecución manual en una instancia de prueba independiente.

## Pruebas

El primer arranque incluye 13 trabajadores, 8 cargos, 3 sedes con dispositivos, 6 documentos, 37 marcaciones y 12 inducciones. Los reportes de asistencia pueden probarse con el 19 o 20 de octubre de 2026. C12 empieza vacío porque los datos iniciales se cargan antes de crear los triggers. Luego lista las operaciones confirmadas en la base.
