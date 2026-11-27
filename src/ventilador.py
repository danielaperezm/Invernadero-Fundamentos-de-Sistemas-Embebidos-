# ## ############################################################
#
# ventilador.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

import RPi.GPIO as GPIO

class Ventilador:
    def __init__(self, SignalVentiladorIN1, SignalVentiladorIN2, EnableVentilador):

        self.SignalVentiladorIN1=SignalVentiladorIN1
        self.SignalVentiladorIN2=SignalVentiladorIN2
        self.EnableVentilador=EnableVentilador  
        
        
        GPIO.setup(self.SignalVentiladorIN1, GPIO.OUT, initial=GPIO.LOW)
        self.pwmSV1 = GPIO.PWM(self.SignalVentiladorIN1, 60)

        GPIO.setup(self.SignalVentiladorIN2, GPIO.OUT, initial=GPIO.LOW)
        self.pwmSV2 = GPIO.PWM(self.SignalVentiladorIN2, 60)
        self.pwmSV1.start(0)
        self.pwmSV2.start(0)
        GPIO.setup(self.EnableVentilador, GPIO.OUT, initial=GPIO.LOW)
        



    def Ventilar(self, duty):
        GPIO.output(self.EnableVentilador, GPIO.HIGH)
        self.pwmSV1.ChangeDutyCycle(duty)
        self.pwmSV2.ChangeDutyCycle(0)




    def extraer(self, duty):
        GPIO.output(self.EnableVentilador, GPIO.HIGH)
        self.pwmSV1.ChangeDutyCycle(0)
        self.pwmSV2.ChangeDutyCycle(duty)




    def detenerVentilador(self):
        GPIO.output(self.EnableVentilador, GPIO.LOW)
        



        

