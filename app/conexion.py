"""Abre la conexión a la instancia local de MySQL."""
import os

import mysql.connector


def conectar():
    return mysql.connector.connect(
        host='127.0.0.1', port=int(os.environ['REGISTRO_PUERTO_MYSQL']), user='registro',
        password=os.environ['REGISTRO_CLAVE'], database='registro_trabajadores',
        charset='utf8mb4', use_pure=True, connection_timeout=6,
    )
