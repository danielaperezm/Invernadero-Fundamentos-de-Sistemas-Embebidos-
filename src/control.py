# ## ############################################################
#
# control.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

import collections
import copy
import threading
import time
import traceback
from datetime import datetime, timedelta

import almacenamiento
import validacion
from hardware import Hardware
from PID import PID

PERIODO_CONTROL = 2.0
PERIODO_REGISTRO = 10.0
MAX_MINUTOS_RECUPERAR = 5

LIMITE_SEGURIDAD = 45.0
REARME_SEGURIDAD = 37.0

MEZCLA_BASE = 20
MEZCLA_ALTA = 40
DIF_ACTIVAR = 3.0
DIF_DESACTIVAR = 3.0

EXT_ACTIVAR = 3.0
EXT_DESACTIVAR = 2.0
EXT_VEL_MIN = 20
EXT_VEL_MAX = 32
EXT_EXCESO_MAX = 8.0

VENTANA_CORTA = 600
PUNTOS_CORTO = 300
PUNTOS_LARGO = 8700
MAX_PUNTOS_WEB = 360

ALERTAS = ("sensor_invalido", "sin_sensores", "limite_seguridad", "i2c_error", "nivel_alto")


class OperacionNoPermitida(Exception):
    pass




def redondear(valor, decimales):
    return None if valor is None else round(valor, decimales)




class Controlador:
    def __init__(self):
        self.lock = threading.Lock()
        self.detener = threading.Event()
        self.estado = almacenamiento.cargar_configuracion()
        self.estado.update({
            "t1": None, "t2": None, "promedio": None, "nivel_agua": None,
            "foco": 0.0, "mezcla": 0, "extractor": 0, "bomba": False,
            "manual_foco": 0, "manual_mezcla": 0, "manual_extractor": 0, "manual_bomba": False,
            "riego_restante_s": 0,
            "alertas": {a: False for a in ALERTAS},
            "avisos_hardware": [],
            "actualizado": None,
            "hora_servidor": None,
        })
        self.hw = Hardware()
        self.estado["avisos_hardware"] = list(self.hw.avisos)
        self.pid = PID()
        self.reiniciar_pid = True
        self.limite_activo = False
        self.mezcla_alta = False
        self.extractor_activo = False
        self.bomba_auto = False
        self.riego_hasta = 0.0
        self.ultimo_minuto = None
        self.disparados = set()
        self.alertas_previas = dict(self.estado["alertas"])
        self.bomba_previa = False
        self.ultimo_registro = time.monotonic() - PERIODO_REGISTRO
        self.memoria_corta = collections.deque(maxlen=PUNTOS_CORTO)
        self.memoria_larga = collections.deque(maxlen=PUNTOS_LARGO)
        for r in almacenamiento.leer_datos_desde(time.time() - 86400):
            self.memoria_larga.append((r.get("ts"), r.get("t1"), r.get("t2"), r.get("foco"), r.get("nivel")))




    def obtener_estado(self):
        with self.lock:
            return copy.deepcopy(self.estado)




    def _guardar_config(self):
        almacenamiento.guardar_configuracion({k: self.estado[k] for k in validacion.CONFIG_DEFECTO})




    def _exigir_manual(self, mensaje):
        if self.estado["modo"] != "manual":
            raise OperacionNoPermitida(mensaje)




    def cambiar_modo(self, modo):
        with self.lock:
            if self.estado["modo"] == modo:
                return
            self.estado["modo"] = modo
            self.estado.update(manual_foco=0, manual_mezcla=0, manual_extractor=0, manual_bomba=False)
            self.riego_hasta = 0.0
            if modo == "automatico":
                self.reiniciar_pid = True
            self._guardar_config()
        almacenamiento.registrar_evento("modo", modo)




    def cambiar_consigna(self, valor):
        with self.lock:
            self.estado["consigna"] = valor
            self._guardar_config()
        almacenamiento.registrar_evento("consigna", valor)




    def control_manual(self, cambios):
        with self.lock:
            self._exigir_manual("El control manual solo está disponible en modo manual")
            for clave, valor in cambios.items():
                self.estado["manual_" + clave] = valor




    def cambiar_niveles(self, encender, apagar):
        with self.lock:
            self._exigir_manual("Los umbrales de nivel se editan en modo manual")
            self.estado["nivel_encender"] = encender
            self.estado["nivel_apagar"] = apagar
            self._guardar_config()
        almacenamiento.registrar_evento("niveles", [encender, apagar])




    def agregar_horario(self, tipo, item):
        with self.lock:
            lista = self.estado["horarios_" + tipo]
            if len(lista) >= validacion.MAX_HORARIOS:
                raise OperacionNoPermitida(f"Se permiten como máximo {validacion.MAX_HORARIOS} horarios de {tipo}")
            lista.append(item)
            lista.sort(key=lambda h: h["hora"])
            self._guardar_config()




    def borrar_horario(self, tipo, indice):
        with self.lock:
            lista = self.estado["horarios_" + tipo]
            if not 0 <= indice < len(lista):
                raise ValueError("Índice de horario inválido")
            lista.pop(indice)
            self._guardar_config()




    def historial(self, ventana):
        desde = time.time() - ventana
        with self.lock:
            fuente = self.memoria_corta if ventana <= VENTANA_CORTA else self.memoria_larga
            puntos = [p for p in fuente if p[0] is not None and p[0] >= desde]
        paso = max(1, -(-len(puntos) // MAX_PUNTOS_WEB))
        puntos = puntos[::paso]
        return {
            "ventana": ventana,
            "ts": [p[0] for p in puntos],
            "t1": [p[1] for p in puntos],
            "t2": [p[2] for p in puntos],
            "foco": [p[3] for p in puntos],
            "nivel": [p[4] for p in puntos],
        }




    def _procesar_horarios(self, ahora):
        minuto = ahora.replace(second=0, microsecond=0)
        desde = self.ultimo_minuto if self.ultimo_minuto is not None else minuto
        if desde > minuto or minuto - desde > timedelta(minutes=MAX_MINUTOS_RECUPERAR):
            desde = minuto  # el reloj saltó (ajuste de hora / NTP): no recuperar horarios viejos
        self.ultimo_minuto = minuto
        fechas_por_hora = {}
        m = desde
        while m <= minuto:
            fechas_por_hora[m.strftime("%H:%M")] = m.date().isoformat()
            m += timedelta(minutes=1)
        fecha_minima = desde.date().isoformat()
        self.disparados = {c for c in self.disparados if c[0] >= fecha_minima}

        nueva_consigna = None
        riegos = []
        for h in self.estado["horarios_temperatura"]:
            fecha = fechas_por_hora.get(h["hora"])
            clave = (fecha, "temperatura", h["hora"], h["objetivo"])
            if fecha and clave not in self.disparados:
                self.disparados.add(clave)
                nueva_consigna = h["objetivo"]
        for h in self.estado["horarios_riego"]:
            fecha = fechas_por_hora.get(h["hora"])
            clave = (fecha, "riego", h["hora"], h["duracion_s"])
            if fecha and clave not in self.disparados:
                self.disparados.add(clave)
                self.riego_hasta = max(self.riego_hasta, time.time() + h["duracion_s"])
                riegos.append(h["duracion_s"])
        return nueva_consigna, riegos




    def _automatico(self, t1, t2, promedio, nivel, dt):
        e = self.estado
        consigna = e["consigna"]
        if promedio is None or self.limite_activo:
            self.pid.reiniciar()
            foco = 0.0
        else:
            foco = self.pid.calcular(consigna, promedio, dt)

        if t1 is not None and t2 is not None:
            diferencia = abs(t1 - t2)
            if not self.mezcla_alta and diferencia > DIF_ACTIVAR:
                self.mezcla_alta = True
            elif self.mezcla_alta and diferencia < DIF_DESACTIVAR:
                self.mezcla_alta = False
        mezcla = MEZCLA_ALTA if self.mezcla_alta else MEZCLA_BASE

        extractor = 0
        if promedio is None:
            self.extractor_activo = False
        else:
            exceso = promedio - consigna
            if not self.extractor_activo and exceso > EXT_ACTIVAR:
                self.extractor_activo = True
            elif self.extractor_activo and exceso < EXT_DESACTIVAR:
                self.extractor_activo = False
            if self.extractor_activo:
                fraccion = (exceso - EXT_DESACTIVAR) / (EXT_EXCESO_MAX - EXT_DESACTIVAR)
                extractor = round(EXT_VEL_MIN + max(0.0, min(1.0, fraccion)) * (EXT_VEL_MAX - EXT_VEL_MIN))

        bomba = False
        if nivel is not None:
            if nivel < e["nivel_encender"]:
                self.bomba_auto = True
            elif nivel >= e["nivel_apagar"]:
                self.bomba_auto = False
                self.riego_hasta = 0.0
            bomba = self.bomba_auto or time.time() < self.riego_hasta
        if time.time() >= self.riego_hasta:
            self.riego_hasta = 0.0
        return foco, mezcla, extractor, bomba




    def _ciclo(self, dt):
        t1, t2 = self.hw.leer_temperaturas()
        nivel = self.hw.leer_nivel()
        ahora = time.time()

        validas = [t for t in (t1, t2) if t is not None]
        promedio = sum(validas) / len(validas) if validas else None
        if validas and max(validas) > LIMITE_SEGURIDAD:
            self.limite_activo = True
        elif self.limite_activo and validas and max(validas) < REARME_SEGURIDAD:
            self.limite_activo = False

        eventos = []
        with self.lock:
            e = self.estado
            if self.reiniciar_pid:
                self.pid.reiniciar()
                self.reiniciar_pid = False
                self.mezcla_alta = self.extractor_activo = self.bomba_auto = False
            automatico = e["modo"] == "automatico"
            if automatico:
                nueva_consigna, riegos = self._procesar_horarios(datetime.now())
                if nueva_consigna is not None:
                    e["consigna"] = nueva_consigna
                    self._guardar_config()
                    eventos.append(("consigna_programada", nueva_consigna))
                eventos += [("riego_programado_s", d) for d in riegos]
                foco, mezcla, extractor, bomba = self._automatico(t1, t2, promedio, nivel, dt)
            else:
                self.ultimo_minuto = None
                foco, mezcla, extractor, bomba = e["manual_foco"], e["manual_mezcla"], e["manual_extractor"], e["manual_bomba"]
            if promedio is None or self.limite_activo:
                foco = 0.0
            if automatico and self.limite_activo:
                mezcla, extractor = MEZCLA_ALTA, EXT_VEL_MAX
            nivel_apagar = e["nivel_apagar"]

        self.hw.aplicar_mezcla(mezcla)
        self.hw.aplicar_extractor(extractor)
        self.hw.aplicar_bomba(bomba)
        enviado = self.hw.enviar_potencia(foco)

        alertas = {
            "sensor_invalido": len(validas) < 2,
            "sin_sensores": not validas,
            "limite_seguridad": self.limite_activo,
            "i2c_error": not enviado or nivel is None,
            "nivel_alto": not automatico and bomba and nivel is not None and nivel >= nivel_apagar,
        }
        for clave, valor in alertas.items():
            if valor != self.alertas_previas.get(clave):
                eventos.append(("alerta_" + clave, valor))
        self.alertas_previas = alertas
        if bomba != self.bomba_previa:
            eventos.append(("bomba", bomba))
            self.bomba_previa = bomba

        punto = (round(ahora, 1), redondear(t1, 2), redondear(t2, 2), round(foco, 1), redondear(nivel, 1))
        registrar = time.monotonic() - self.ultimo_registro >= PERIODO_REGISTRO
        with self.lock:
            e.update(
                t1=punto[1], t2=punto[2], promedio=redondear(promedio, 2),
                nivel_agua=punto[4], foco=punto[3], mezcla=mezcla, extractor=extractor,
                bomba=bomba, alertas=alertas, actualizado=punto[0],
                hora_servidor=datetime.now().strftime("%H:%M:%S"),
                riego_restante_s=max(0, int(self.riego_hasta - ahora)) if self.riego_hasta else 0,
            )
            self.memoria_corta.append(punto)
            if registrar:
                self.memoria_larga.append(punto)
                self.ultimo_registro = time.monotonic()
                registro = {
                    "ts": punto[0], "tipo": "dato", "t1": punto[1], "t2": punto[2],
                    "promedio": e["promedio"], "nivel": e["nivel_agua"],
                    "foco": punto[3], "bomba": bomba, "mezcla": mezcla, "extractor": extractor,
                    "modo": e["modo"], "consigna": e["consigna"],
                }

        for nombre, valor in eventos:
            almacenamiento.registrar_evento(nombre, valor)
        if registrar:
            almacenamiento.registrar(registro)




    def ejecutar(self):
        anterior = None
        while not self.detener.is_set():
            inicio = time.monotonic()
            dt = PERIODO_CONTROL if anterior is None else inicio - anterior
            anterior = inicio
            try:
                self._ciclo(dt)
            except Exception:
                traceback.print_exc()
                try:
                    self.hw.enviar_potencia(0)
                except Exception:
                    pass
            self.detener.wait(max(0.05, PERIODO_CONTROL - (time.monotonic() - inicio)))
        self.hw.apagar_todo()



