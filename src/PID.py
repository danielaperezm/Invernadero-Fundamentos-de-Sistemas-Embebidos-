# ## ############################################################
#
# PID.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

KP = 8.0
KI = 0.02
KD = 40.0
SALIDA_MIN = 0.0
SALIDA_MAX = 100.0


class PID:
    def __init__(self, kp=KP, ki=KI, kd=KD, salida_min=SALIDA_MIN, salida_max=SALIDA_MAX):
        self.kp = kp
        self.ki = ki
        self.kd = kd
        self.salida_min = salida_min
        self.salida_max = salida_max
        self.reiniciar()




    def reiniciar(self):
        self.integral = 0.0
        self.medicion_anterior = None




    def calcular(self, consigna, medicion, dt):
        error = consigna - medicion
        p = self.kp * error

        d = 0.0
        if self.medicion_anterior is not None and dt > 0:
            d = -self.kd * (medicion - self.medicion_anterior) / dt
        self.medicion_anterior = medicion

        integral = self.integral + self.ki * error * dt
        salida = p + integral + d
        satura_arriba = salida > self.salida_max and error > 0
        satura_abajo = salida < self.salida_min and error < 0
        if not (satura_arriba or satura_abajo):
            self.integral = max(self.salida_min, min(self.salida_max, integral))

        salida = p + self.integral + d
        salida = max(self.salida_min, min(self.salida_max, salida))
        if error < 0:
            salida = self.salida_min
        return salida
