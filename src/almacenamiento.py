# ## ############################################################
#
# almacenamiento.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

import json
import os
import threading
import time

import validacion

CARPETA = os.path.dirname(os.path.abspath(__file__))
ARCHIVO_CONFIG = os.path.join(CARPETA, "configuracion.json")
ARCHIVO_HISTORIAL = os.path.join(CARPETA, "historial.jsonl")
ARCHIVO_HISTORIAL_VIEJO = os.path.join(CARPETA, "historial.1.jsonl")
TAMANO_MAX_HISTORIAL = 5 * 1024 * 1024

_lock_config = threading.Lock()
_lock_historial = threading.Lock()


def cargar_configuracion():
    try:
        with open(ARCHIVO_CONFIG, encoding="utf-8") as f:
            datos = json.load(f)
    except (OSError, ValueError):
        datos = None
    config = validacion.normalizar_configuracion(datos)
    if datos is None:
        guardar_configuracion(config)
    return config




def guardar_configuracion(config):
    temporal = ARCHIVO_CONFIG + ".tmp"
    with _lock_config:
        with open(temporal, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporal, ARCHIVO_CONFIG)




def registrar(registro):
    linea = json.dumps(registro, ensure_ascii=False) + "\n"
    with _lock_historial:
        try:
            if os.path.getsize(ARCHIVO_HISTORIAL) > TAMANO_MAX_HISTORIAL:
                os.replace(ARCHIVO_HISTORIAL, ARCHIVO_HISTORIAL_VIEJO)
        except OSError:
            pass
        with open(ARCHIVO_HISTORIAL, "a", encoding="utf-8") as f:
            f.write(linea)




def registrar_evento(evento, valor):
    print(f"[evento] {evento} = {valor}")
    registrar({"ts": round(time.time(), 1), "tipo": "evento", "evento": evento, "valor": valor})




def leer_datos_desde(desde_ts):
    datos = []
    for archivo in (ARCHIVO_HISTORIAL_VIEJO, ARCHIVO_HISTORIAL):
        try:
            with open(archivo, encoding="utf-8") as f:
                for linea in f:
                    try:
                        registro = json.loads(linea)
                    except ValueError:
                        continue
                    if registro.get("tipo") == "dato" and registro.get("ts", 0) >= desde_ts:
                        datos.append(registro)
        except OSError:
            pass
    return datos
