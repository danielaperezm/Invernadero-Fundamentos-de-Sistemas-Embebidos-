# ## ############################################################
#
# hardware.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

import glob
import math
import os
import time

PINES_MEZCLA = (19, 26, 13)
PINES_EXTRACTOR = (16, 20, 12)
PIN_BOMBA = 21
SENSORES_DS18B20 = ["28-3a73c1356461", None]
RUTA_1WIRE = "/sys/bus/w1/devices"
REINTENTOS_I2C = 2
FALLAS = {f for f in os.environ.get("INVERNADERO_FALLAS", "").replace(" ", "").split(",") if f}

try:
    import RPi.GPIO as GPIO
    from ventilador import Ventilador
    from bombaAgua import BombaAgua
    ERROR_GPIO = None
except Exception as ex:
    GPIO = None
    ERROR_GPIO = ex

try:
    import picoI2C
except Exception:
    picoI2C = None

try:
    from sensorTemperatura1_Wire import SensorTemperatura1_Wire
except Exception:
    SensorTemperatura1_Wire = None

class Hardware:
    def __init__(self):
        self.avisos = []
        self.mezcla = None
        self.extractor = None
        self.bomba = None
        if GPIO is not None:
            GPIO.setwarnings(False)
            GPIO.setmode(GPIO.BCM)
            self.mezcla = Ventilador(*PINES_MEZCLA)
            self.extractor = Ventilador(*PINES_EXTRACTOR)
            self.bomba = BombaAgua(PIN_BOMBA)
        else:
            self.avisos.append(f"GPIO no disponible: {ERROR_GPIO}")
        if picoI2C is None:
            self.avisos.append("smbus2 no disponible")
        if FALLAS:
            self.avisos.append("Fallas simuladas: " + ", ".join(sorted(FALLAS)))

        self.ids_temp = list(SENSORES_DS18B20)
        self.sensores_temp = [None, None]
        self.ultimo_error_i2c = ""




    def _completar_ids(self):
        encontrados = sorted(os.path.basename(p) for p in glob.glob(os.path.join(RUTA_1WIRE, "28-*")))
        for i in range(2):
            if not self.ids_temp[i]:
                libres = [x for x in encontrados if x not in self.ids_temp]
                if libres:
                    self.ids_temp[i] = libres[0]




    def _leer_ds18b20(self, i):
        if f"t{i + 1}" in FALLAS or SensorTemperatura1_Wire is None:
            return None
        try:
            if self.sensores_temp[i] is None:
                self._completar_ids()
                if not self.ids_temp[i]:
                    return None
                self.sensores_temp[i] = SensorTemperatura1_Wire(self.ids_temp[i])
                t = self.sensores_temp[i].temperatura
            else:
                t = self.sensores_temp[i].readTemperature()
        except Exception:
            self.sensores_temp[i] = None
            return None
        if t is None or t == 85.0 or not -30.0 <= t <= 125.0:
            return None
        return t




    def leer_temperaturas(self):
        return self._leer_ds18b20(0), self._leer_ds18b20(1)




    def _fallo_i2c(self, mensaje):
        if mensaje != self.ultimo_error_i2c:
            print(f"[i2c] error: {mensaje}")
        self.ultimo_error_i2c = mensaje
        time.sleep(0.05)




    def enviar_potencia(self, potencia):
        if "i2c" in FALLAS or picoI2C is None:
            return False
        for _ in range(REINTENTOS_I2C):
            if picoI2C.writePower(float(potencia)):
                self.ultimo_error_i2c = ""
                return True
            self._fallo_i2c("no se pudo enviar la potencia a la Pico")
        return False




    def leer_nivel(self):
        if "i2c" in FALLAS or picoI2C is None:
            return None
        for _ in range(REINTENTOS_I2C):
            nivel = picoI2C.readNivelAgua()
            if math.isfinite(nivel) and 0.0 <= nivel <= 100.0:
                return nivel
            self._fallo_i2c("no se pudo leer el nivel de agua de la Pico")
        return None




    def aplicar_mezcla(self, duty):
        if self.mezcla is None:
            return
        if duty <= 0:
            self.mezcla.detenerVentilador()
        else:
            self.mezcla.Ventilar(duty)




    def aplicar_extractor(self, duty):
        if self.extractor is None:
            return
        if duty <= 0:
            self.extractor.detenerVentilador()
        else:
            self.extractor.extraer(duty)




    def aplicar_bomba(self, encendida):
        if self.bomba is not None:
            self.bomba.activarBomba(1 if encendida else 0)




    def apagar_todo(self):
        self.enviar_potencia(0)
        self.aplicar_mezcla(0)
        self.aplicar_extractor(0)
        self.aplicar_bomba(False)
        if GPIO is not None:
            GPIO.cleanup()
        if picoI2C is not None:
            picoI2C.cerrarBus()
