# ## ############################################################
#
# sensorTemperatura1_Wire.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

#Sensores ID: 28-3a73c1356461

class SensorTemperatura1_Wire:
    def __init__(self, Temperature1Wire_ID):
        self.Temperature1Wire_ID=Temperature1Wire_ID
        self.ruta = f'/sys/bus/w1/devices/{self.Temperature1Wire_ID}/w1_slave'
        self.temperatura = self.readTemperature()
        
        
    
    
    def readTemperature(self):
        with open(self.ruta) as tempInfo:
            datos= tempInfo.readlines()
            
        if datos[0].strip().endswith('YES'):
            self.temperatura= float(datos[1].split('t=')[1]) / 1000.0
            return self.temperatura
            
        self.temperatura = None
        return None
    

