# ## ############################################################
#
# picoI2C.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

import smbus2
import struct

SLAVE_ADDR = 0x0A
BUS = 1
i2c = None


def abrirBus():
	global i2c
	if i2c is None:
		i2c = smbus2.SMBus(BUS)
	return i2c




def cerrarBus():
	global i2c
	try:
		if i2c is not None:
			i2c.close()
	except:
		pass
	i2c = None




def readNivelAgua():
	try:
		msg = smbus2.i2c_msg.read(SLAVE_ADDR, 4)
		abrirBus().i2c_rdwr(msg)
		data = list(msg)
		ba = bytearray()
		for c in data:
			ba.append(int(c))
		nivel = struct.unpack('<f', ba)[0]
		return nivel
	except:
		cerrarBus()
		return -1




def writePower(pwr):
	try:
		data = struct.pack('<f', pwr)
		msg = smbus2.i2c_msg.write(SLAVE_ADDR, data)
		abrirBus().i2c_rdwr(msg)
		return True
	except:
		cerrarBus()
		return False
