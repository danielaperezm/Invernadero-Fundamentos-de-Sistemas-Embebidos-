# ## ############################################################
#
# bombaAgua.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

import RPi.GPIO as GPIO
#GPIO 21

class BombaAgua:
    def __init__(self, gpioBombaAgua):
        self.gpioBombaAgua=gpioBombaAgua
        GPIO.setup(self.gpioBombaAgua, GPIO.OUT, initial=GPIO.LOW)




    def activarBomba(self, state):
        if (state==1):
            GPIO.output(self.gpioBombaAgua, GPIO.HIGH)
        elif(state==0):
            GPIO.output(self.gpioBombaAgua, GPIO.LOW)
