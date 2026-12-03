"""Instala MySQL en el perfil de Windows y administra el arranque del servidor local."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import threading
import time
from urllib.error import URLError
from urllib.request import urlopen
import webbrowser
import zipfile

if os.name == 'nt':
    import msvcrt

PROYECTO = Path(__file__).resolve().parents[1]
APP = PROYECTO / 'app'
sys.path.insert(0, str(APP))

MYSQL_ZIP = 'mysql-8.4.13-winx64.zip'
MYSQL_URL = 'https://cdn.mysql.com/archives/mysql-8.4/' + MYSQL_ZIP
MYSQL_SHA256 = 'e9cd98b1d23f122987b1afca26ad942efec5891481103d48ae3cde237fa3ea54'
VC_URL = 'https://aka.ms/vc14/vc_redist.x64.exe'
PUERTO_WEB = 8766
URL = f'http://127.0.0.1:{PUERTO_WEB}/'
SIN_VENTANA = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


@contextmanager
def bloqueo(carpeta, nombre, espera=0):
    """Windows libera el bloqueo cuando se cierra el proceso, incluso tras un fallo."""
    with (carpeta / nombre).open('a+b') as archivo:
        if archivo.tell() == 0:
            archivo.write(b'0')
            archivo.flush()
        limite = time.monotonic() + espera
        while True:
            archivo.seek(0)
            try:
                msvcrt.locking(archivo.fileno(), msvcrt.LK_NBLCK, 1)
                break
            except OSError:
                if time.monotonic() >= limite:
                    yield False
                    return
                time.sleep(0.5)
        try:
            yield True
        finally:
            archivo.seek(0)
            msvcrt.locking(archivo.fileno(), msvcrt.LK_UNLCK, 1)


def descargar(url, ruta):
    with urlopen(url, timeout=60) as respuesta, ruta.open('wb') as salida:
        total = int(respuesta.headers.get('Content-Length') or 0)
        copiados = 0
        while bloque := respuesta.read(1024 * 1024):
            salida.write(bloque)
            copiados += len(bloque)
            if total and copiados % (16 * 1024 * 1024) == 0:
                print(f'  {100 * copiados // total}% descargado', flush=True)


def instalar_mysql(carpeta):
    mysql = carpeta / 'mysql'
    if (mysql / 'bin/mysqld.exe').is_file():
        return mysql

    paquete_local = PROYECTO / MYSQL_ZIP
    descarga = carpeta / 'mysql.descarga'
    temporal = carpeta / 'mysql.extraccion'
    if temporal.exists():
        shutil.rmtree(temporal)
    try:
        if paquete_local.is_file():
            paquete = paquete_local
        else:
            print('Descargando MySQL 8.4 desde Oracle (268 MB)...', flush=True)
            try:
                descargar(MYSQL_URL, descarga)
            except (OSError, URLError) as error:
                raise RuntimeError(f'No se pudo descargar MySQL. Revise Internet y vuelva a intentar. '
                                   f'También puede colocar {MYSQL_ZIP} junto al ejecutable.') from error
            paquete = descarga
        with paquete.open('rb') as archivo:
            huella = hashlib.file_digest(archivo, 'sha256').hexdigest()
        if huella != MYSQL_SHA256:
            raise RuntimeError('El archivo de MySQL no coincide con el paquete oficial esperado.')
        print('Extrayendo MySQL en el perfil de Windows...', flush=True)
        with zipfile.ZipFile(paquete) as archivo:
            # Los símbolos de depuración y archivos de enlace solo se usan al desarrollar MySQL.
            componentes = [entrada for entrada in archivo.infolist()
                           if Path(entrada.filename).suffix.lower() not in {'.pdb', '.lib'}]
            archivo.extractall(temporal, componentes)
        (temporal / MYSQL_ZIP.removesuffix('.zip')).rename(mysql)
    finally:
        descarga.unlink(missing_ok=True)
        if temporal.exists():
            shutil.rmtree(temporal)
    return mysql


def ejecutar(argumentos, **opciones):
    return subprocess.run(argumentos, creationflags=SIN_VENTANA, **opciones)


def verificar_runtime(carpeta, mysql):
    comando = [mysql / 'bin/mysqld.exe', '--no-defaults', '--version']
    estado = ejecutar(comando, capture_output=True, timeout=25)
    if estado.returncode == 0:
        return
    if (estado.returncode & 0xFFFFFFFF) != 0xC0000135:
        raise RuntimeError('No se pudo ejecutar el binario local de MySQL.')
    print('Instalando el componente de Visual C++ de Microsoft. Acepte el aviso de Windows si aparece.',
          flush=True)
    instalador = carpeta / 'vc_redist.x64.exe'
    try:
        descargar(VC_URL, instalador)
        powershell = Path(os.environ['SystemRoot']) / 'System32/WindowsPowerShell/v1.0/powershell.exe'
        script = (
            "$firma = Get-AuthenticodeSignature -LiteralPath $env:REGISTRO_REDIST; "
            "if ($firma.Status -ne 'Valid' -or "
            "$firma.SignerCertificate.Subject -notmatch '(^|, )CN=Microsoft Corporation(,|$)') { exit 1 }; "
            "$p = Start-Process -FilePath $env:REGISTRO_REDIST "
            "-ArgumentList '/install /quiet /norestart' -Wait -PassThru; exit $p.ExitCode"
        )
        resultado = ejecutar([powershell, '-NoProfile', '-NonInteractive', '-Command', script],
                              env={**os.environ, 'REGISTRO_REDIST': str(instalador)}, timeout=600)
        if resultado.returncode == 3010:
            raise RuntimeError('Reinicie Windows para completar Visual C++ y vuelva a abrir el programa.')
        if ejecutar(comando, capture_output=True, timeout=25).returncode != 0:
            raise RuntimeError('Instale Microsoft Visual C++ Redistributable x64 y vuelva a iniciar.')
    finally:
        instalador.unlink(missing_ok=True)


def escribir_json(ruta, datos):
    temporal = ruta.with_suffix('.tmp')
    temporal.write_text(json.dumps(datos), encoding='utf-8')
    temporal.replace(ruta)


def leer_config(carpeta):
    ruta = carpeta / 'conexion.json'
    if not ruta.exists():
        if (carpeta / 'datos').exists():
            raise RuntimeError('Falta conexion.json para la base existente. Restaure ese archivo desde su copia.')
        escribir_json(ruta, {'admin': secrets.token_hex(32), 'app': secrets.token_hex(32)})
    return json.loads(ruta.read_text(encoding='utf-8'))


def puerto_libre():
    with socket.socket() as enlace:
        enlace.bind(('127.0.0.1', 0))
        return enlace.getsockname()[1]


class BaseLocal:
    def __init__(self, carpeta, mysql, datos, clave):
        self.carpeta = carpeta
        self.bin = mysql / 'bin'
        self.puerto = puerto_libre()
        self.datos = datos
        self.proceso = None
        self.opciones = carpeta / 'mysql-cliente.ini'
        self.opciones.write_text(
            f'[client]\nuser=registro_admin\npassword={clave}\n'
            f'host=127.0.0.1\nport={self.puerto}\nprotocol=TCP\nconnect-timeout=3\n',
            encoding='ascii',
        )
        self.argumentos = [
            self.bin / 'mysqld.exe', '--no-defaults',
            '--basedir=' + mysql.as_posix(), '--datadir=' + datos.as_posix(),
            '--log-error=' + (carpeta / 'mysql.log').as_posix(),
        ]

    def iniciar(self, inicializar=None):
        if inicializar:
            ejecutar([*self.argumentos, '--initialize-insecure'], timeout=150, check=True)
        opciones = [
            '--bind-address=127.0.0.1', f'--port={self.puerto}',
            '--mysqlx=OFF', '--skip-log-bin',
        ]
        if inicializar:
            opciones.append('--init-file=' + inicializar.as_posix())
        self.proceso = subprocess.Popen(
            [*self.argumentos, *opciones], creationflags=SIN_VENTANA,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        limite = time.monotonic() + 100
        while time.monotonic() < limite and self.proceso.poll() is None:
            estado = self.consultar('SELECT 1', error_esperado=True)
            if estado.returncode == 0:
                return
            time.sleep(0.7)
        raise RuntimeError('MySQL no pudo iniciar. Consulte mysql.log en la carpeta de datos.')

    def consultar(self, consulta=None, archivo=None, error_esperado=False):
        argumentos = [self.bin / 'mysql.exe', '--defaults-file=' + str(self.opciones),
                      '--no-login-paths', '--batch', '--skip-column-names',
                      '--default-character-set=utf8mb4']
        if consulta:
            argumentos.extend(['--execute', consulta])
        resultado = ejecutar(argumentos, stdin=archivo, capture_output=True, timeout=180)
        if resultado.returncode and not error_esperado:
            detalle = resultado.stderr.decode('utf-8', errors='replace').strip()
            raise RuntimeError(f'Falló la configuración de MySQL. {detalle}')
        return resultado

    def cerrar(self):
        try:
            if self.proceso and self.proceso.poll() is None:
                try:
                    ejecutar([self.bin / 'mysqladmin.exe', '--defaults-file=' + str(self.opciones),
                              '--no-login-paths', 'shutdown'], capture_output=True, timeout=40)
                    self.proceso.wait(timeout=15)
                except (OSError, subprocess.TimeoutExpired):
                    self.proceso.kill()
                    self.proceso.wait(timeout=10)
                    raise RuntimeError('MySQL no respondió al cierre. Consulte mysql.log.')
        finally:
            self.opciones.unlink(missing_ok=True)


def preparar_datos(carpeta, mysql, config):
    destino = carpeta / 'datos'
    if destino.exists():
        return destino
    temporal = carpeta / 'datos.preparacion'
    if temporal.exists():
        shutil.rmtree(temporal)

    inicio_sql = carpeta / 'mysql-inicio.sql'
    inicio_sql.write_text(
        f"ALTER USER 'root'@'localhost' IDENTIFIED BY '{config['admin']}';\n"
        f"CREATE USER 'registro_admin'@'127.0.0.1' IDENTIFIED BY '{config['admin']}';\n"
        "GRANT ALL PRIVILEGES ON *.* TO 'registro_admin'@'127.0.0.1' WITH GRANT OPTION;\n",
        encoding='ascii',
    )
    base = BaseLocal(carpeta, mysql, temporal, config['admin'])
    try:
        base.iniciar(inicializar=inicio_sql)
        copia = PROYECTO / 'copia_registro.sql'
        sql = PROYECTO / 'sql'
        archivos = [copia] if copia.is_file() else [
            sql / nombre for nombre in (
                '01_crear_bd.sql', '02_insertar_datos.sql', '04_procedimientos.sql',
                '05_triggers.sql', '06_procedimientos_complementarios.sql', '07_instalacion.sql',
            )
        ]
        for ruta in archivos:
            with ruta.open('rb') as archivo:
                base.consultar(archivo=archivo)
        # CREATE USER se reserva para la instancia dedicada a la aplicación.
        cuenta = "'registro'@'127.0.0.1'"
        base.consultar(f"CREATE USER {cuenta} IDENTIFIED BY '{config['app']}'; "
                       f"GRANT ALL PRIVILEGES ON registro_trabajadores.* TO {cuenta};")
        configurar_app(config, base.puerto)
        comprobar_bd()
    finally:
        try:
            base.cerrar()
        finally:
            inicio_sql.unlink(missing_ok=True)
    temporal.rename(destino)
    return destino


def configurar_app(config, puerto):
    os.environ['REGISTRO_PUERTO_MYSQL'] = str(puerto)
    os.environ['REGISTRO_CLAVE'] = config['app']


def comprobar_bd():
    from main import base_datos, consultar, llamar_listado
    with base_datos() as conexion:
        version = consultar(conexion, 'SELECT version FROM instalacion_registro WHERE version = 1')
        if not version:
            raise RuntimeError('La instalación SQL está incompleta.')
        consultar(conexion, 'SELECT nombre_adjunto FROM trabajador LIMIT 0')
        consultar(conexion, 'SELECT id_auditoria FROM auditoria LIMIT 0')
        llamar_listado(conexion, 'sp_listar_trabajadores')


def servir(carpeta):
    from main import Manejador, ThreadingHTTPServer

    class ServidorLocal(ThreadingHTTPServer):
        allow_reuse_address = False
        daemon_threads = False

        def server_bind(self):
            if os.name == 'nt':
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()

    with bloqueo(carpeta, 'servidor.lock') as adquirido:
        if not adquirido:
            return
        estado = carpeta / 'estado.json'
        detener = carpeta / 'detener'
        estado.unlink(missing_ok=True)
        base = None
        try:
            with ServidorLocal(('127.0.0.1', PUERTO_WEB), Manejador) as servidor:
                acceso = carpeta / 'acceso.json'
                if acceso.is_file():
                    valores = json.loads(acceso.read_text(encoding='utf-8'))
                    os.environ['REGISTRO_LOGIN_USUARIO'] = valores['usuario']
                    os.environ['REGISTRO_LOGIN_CLAVE'] = valores['clave']
                mysql = carpeta / 'mysql'
                config = leer_config(carpeta)
                datos = preparar_datos(carpeta, mysql, config)
                base = BaseLocal(carpeta, mysql, datos, config['admin'])
                base.iniciar()
                configurar_app(config, base.puerto)
                comprobar_bd()

                hilo = threading.Thread(target=servidor.serve_forever)
                hilo.start()
                try:
                    escribir_json(estado, {'puerto_mysql': base.puerto})
                    while not detener.exists() and base.proceso.poll() is None:
                        time.sleep(0.4)
                finally:
                    servidor.shutdown()
                    hilo.join()
        finally:
            estado.unlink(missing_ok=True)
            if base:
                base.cerrar()


def servidor_activo(carpeta):
    with bloqueo(carpeta, 'servidor.lock') as disponible:
        return not disponible


def iniciar(carpeta):
    estado = carpeta / 'estado.json'
    if servidor_activo(carpeta) and estado.exists():
        webbrowser.open(URL)
        return
    if servidor_activo(carpeta):
        raise RuntimeError('El servidor se está cerrando. Vuelva a abrir el ejecutable en unos segundos.')
    with socket.socket() as enlace:
        enlace.settimeout(0.5)
        if enlace.connect_ex(('127.0.0.1', PUERTO_WEB)) == 0:
            raise RuntimeError(f'El puerto {PUERTO_WEB} está en uso. Cierre la instalación anterior u otra aplicación '
                               'que lo esté utilizando y vuelva a iniciar.')
    mysql = instalar_mysql(carpeta)
    verificar_runtime(carpeta, mysql)
    (carpeta / 'detener').unlink(missing_ok=True)
    estado.unlink(missing_ok=True)
    print('Preparando la base de datos local y abriendo el navegador...', flush=True)
    with (carpeta / 'aplicacion.log').open('wb') as registro:
        proceso = subprocess.Popen(
            [sys.executable, '-B', '-u', '-X', 'utf8', __file__, 'servidor'],
            creationflags=SIN_VENTANA, stdin=subprocess.DEVNULL, stdout=registro, stderr=subprocess.STDOUT,
        )
    limite = time.monotonic() + 430
    while time.monotonic() < limite and proceso.poll() is None:
        if estado.exists():
            try:
                with urlopen(URL + 'api/estado', timeout=3) as respuesta:
                    if json.load(respuesta).get('listo') is True:
                        webbrowser.open(URL)
                        return
            except (OSError, URLError):
                pass
        time.sleep(0.6)
    if proceso.poll() is None:
        (carpeta / 'detener').touch()
    raise RuntimeError('No se pudo verificar el inicio. Consulte aplicacion.log y mysql.log.')


def detener_servidor(carpeta):
    if not servidor_activo(carpeta):
        print('El programa ya está detenido.')
        return
    (carpeta / 'detener').touch()
    with bloqueo(carpeta, 'servidor.lock', espera=75) as cerrado:
        if not cerrado:
            raise RuntimeError('El servidor sigue cerrándose. Consulte los archivos de registro.')
        print('Programa detenido. Los registros se guardaron en el perfil de Windows.')


def comandos():
    carpeta = Path(os.environ['LOCALAPPDATA']) / 'RegistroTrabajadores'
    carpeta.mkdir(parents=True, exist_ok=True)
    accion = sys.argv[1]
    if accion == 'servidor':
        servir(carpeta)
        return
    with bloqueo(carpeta, 'operacion.lock') as adquirido:
        if not adquirido:
            print('Hay otra ventana instalando o iniciando el programa.')
            return
        if accion == 'iniciar':
            iniciar(carpeta)
        elif accion == 'detener':
            detener_servidor(carpeta)
        else:
            estado = carpeta / 'estado.json'
            if not servidor_activo(carpeta) or not estado.exists():
                raise RuntimeError('Abra RegistroTrabajadores.exe antes de verificar.')
            puerto = json.loads(estado.read_text(encoding='utf-8'))['puerto_mysql']
            configurar_app(leer_config(carpeta), puerto)
            from verificar import verificar
            verificar()


if __name__ == '__main__':
    try:
        comandos()
    except Exception as error:
        if sys.argv[1] == 'servidor':
            raise
        print(f'Error: {error}', file=sys.stderr)
        print(r'Registros: %LOCALAPPDATA%\RegistroTrabajadores', file=sys.stderr)
        sys.exit(1)
