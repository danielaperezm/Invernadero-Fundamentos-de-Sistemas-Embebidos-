# ## ############################################################
#
# validacion.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

import math
import re

CONSIGNA_MIN = 10.0
CONSIGNA_MAX = 40.0
NIVEL_MIN = 0
NIVEL_MAX = 100
DURACION_RIEGO_MIN = 1
DURACION_RIEGO_MAX = 3600
MAX_HORARIOS = 20
MODOS = ("automatico", "manual")
PATRON_HORA = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")

CONFIG_DEFECTO = {
    "modo": "automatico",
    "consigna": 25.0,
    "nivel_encender": 30,
    "nivel_apagar": 70,
    "horarios_temperatura": [],
    "horarios_riego": [],
}


def numero(valor, nombre, minimo, maximo):
    if isinstance(valor, bool) or not isinstance(valor, (int, float, str)):
        raise ValueError(f"{nombre}: debe ser un número")
    try:
        v = float(valor)
    except ValueError:
        raise ValueError(f"{nombre}: debe ser un número")
    if not math.isfinite(v):
        raise ValueError(f"{nombre}: debe ser un número")
    if not minimo <= v <= maximo:
        raise ValueError(f"{nombre}: debe estar entre {minimo:g} y {maximo:g}")
    return v




def entero(valor, nombre, minimo, maximo):
    v = numero(valor, nombre, minimo, maximo)
    if v != int(v):
        raise ValueError(f"{nombre}: debe ser un número entero")
    return int(v)




def booleano(valor, nombre):
    if not isinstance(valor, bool):
        raise ValueError(f"{nombre}: debe ser verdadero o falso")
    return valor




def hora(valor):
    if not isinstance(valor, str) or not PATRON_HORA.match(valor):
        raise ValueError("hora: formato inválido, use HH:MM entre 00:00 y 23:59")
    return valor




def modo(valor):
    if valor not in MODOS:
        raise ValueError("modo: debe ser 'automatico' o 'manual'")
    return valor




def consigna(valor):
    return round(numero(valor, "Temperatura deseada", CONSIGNA_MIN, CONSIGNA_MAX), 1)




def niveles(encender, apagar):
    encender = entero(encender, "Nivel para encender", NIVEL_MIN, NIVEL_MAX)
    apagar = entero(apagar, "Nivel para apagar", NIVEL_MIN, NIVEL_MAX)
    if encender >= apagar:
        raise ValueError("El nivel para encender debe ser menor que el nivel para apagar")
    return encender, apagar




def horario_temperatura(item):
    if not isinstance(item, dict):
        raise ValueError("Horario de temperatura inválido")
    return {"hora": hora(item.get("hora")), "objetivo": consigna(item.get("objetivo"))}




def horario_riego(item):
    if not isinstance(item, dict):
        raise ValueError("Horario de riego inválido")
    return {
        "hora": hora(item.get("hora")),
        "duracion_s": entero(item.get("duracion_s"), "Duración del riego (s)", DURACION_RIEGO_MIN, DURACION_RIEGO_MAX),
    }




def normalizar_configuracion(datos):
    config = {k: (list(v) if isinstance(v, list) else v) for k, v in CONFIG_DEFECTO.items()}
    if not isinstance(datos, dict):
        return config
    try:
        config["modo"] = modo(datos.get("modo"))
    except ValueError:
        pass
    try:
        config["consigna"] = consigna(datos.get("consigna"))
    except ValueError:
        pass
    try:
        config["nivel_encender"], config["nivel_apagar"] = niveles(datos.get("nivel_encender"), datos.get("nivel_apagar"))
    except ValueError:
        pass
    for clave, validar in (("horarios_temperatura", horario_temperatura), ("horarios_riego", horario_riego)):
        lista = []
        for item in datos.get(clave) or []:
            try:
                lista.append(validar(item))
            except ValueError:
                pass
        config[clave] = lista[:MAX_HORARIOS]
    return config
