# ## ############################################################
#
# archivoPiPico.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
# IMPORTANT: Save in RP2040 as archivoPiPico.py
#
# ## ############################################################

from machine import ADC, Pin, WDT
from utime import sleep_ms, ticks_ms, ticks_diff
import rp2
from i2cslave import I2CSlave
import ustruct

I2C_SLAVE_ADDR = 0x0A
I2C_ID = 0
I2C_SDA = 0
I2C_SCL = 1

PIN_ZX = 2
PIN_TRIAC = 3
PIN_SENSOR_AGUA = 26

sensorSeco = 500
sensorMojado = 45000

WATCHDOG_MS = 5000
PERIODO_SENSADO_MS = 200
USAR_WDT_HARDWARE = True
WDT_HARDWARE_MS = 8000

zxpin = Pin(PIN_ZX, Pin.IN)
trpin = Pin(PIN_TRIAC, Pin.OUT)
sensor_agua = ADC(Pin(PIN_SENSOR_AGUA))


def sensarAgua():
    num_muestras = 20
    suma_lecturas = 0

    for _ in range(num_muestras):
        suma_lecturas += sensor_agua.read_u16()

    lectura_promedio = suma_lecturas / num_muestras
    porcentaje = ((lectura_promedio - sensorSeco) / (sensorMojado - sensorSeco)) * 100
    porcentaje = max(0, min(100, porcentaje))
    return porcentaje


@rp2.asm_pio(set_init=rp2.PIO.OUT_LOW)
def dimmer():
    # 0. Setup: Preload X with timeout, set TRIAC pin low
    set(pin, 0)
    pull()                      # Loads OSR with data
    mov(x, osr)                 # puts OSR contents in X

    # Main loop
    label('waitzx')
    wrap_target()

    # 1. Wait for zero cross falling edge
    wait(0, pin, 0)

    # 2. Update timeout and write it to Y (600us).
    pull(noblock)           # Loads OSR with data
    mov(x, osr)             # puts OSR contents in X
    mov(y, x)               # puts X contents in Y

    # 3. Wait for zero cross rising edge
    wait(1, pin, 0)
    nop()               [4] # When V is low, the TRIAC
                            # pulse needs to be wider.
                            # This delay patches it.

    # 4. Wait timeout (until Y is zero) before sending
    # the ON pulse. Each pulse is 200us
    label('delay')
    jmp(y_dec, 'delay')

    # 5. Send a 2us+ pulse to activate TRIAC
    set(pins, 1)            # At 2.5kHz a pulse is 200us
    set(pins, 0)

    # 6. Close loop (Jump back to wait zx)
    jmp('waitzx')
    wrap()
# end def

# At 60Hz the period is 8.33ms = 8,333us
# At 5kHz the each state machine step takes 200us
# Between the falling and rising edge there is a time window
# in which the new timeout/delay is set.
# The TRIAC needs a 2us pulse to switch on, so one instruction
# shall be enough.
# For an (almost) whole cycle of 8.3ms, the timeout must be
# set to (8300 - Δt - 20*200)/200 = 21
# where Δt is the gap between the zx edges. We assume it is
# zero since it is compensated by the 4cycle delay in the
# state machine for voltage stabilization.

sm = rp2.StateMachine(0,
    dimmer,
    freq=5_000,
    in_base=zxpin,
    set_base=trpin
)
foco_activo = False
ultimo_delay = -1


def iniciarDimmer():
    sm.init(dimmer, freq=5_000, in_base=zxpin, set_base=trpin)
    sm.active(1)


def apagarFoco():
    global foco_activo, ultimo_delay
    sm.active(0)
    sm.exec("set(pins, 0)")
    foco_activo = False
    ultimo_delay = -1


def aplicarPotencia(power):
    global foco_activo, ultimo_delay
    if power <= 0:
        if foco_activo:
            apagarFoco()
        return
    delay = 21 - int(21 * power / 100)
    delay_seguro = max(0, min(21, delay))
    if not foco_activo:
        iniciarDimmer()
        foco_activo = True
    if delay_seguro != ultimo_delay:
        sm.put(delay_seguro)
        ultimo_delay = delay_seguro


def main():
    i2c = I2CSlave(id=I2C_ID, address=I2C_SLAVE_ADDR, sda=I2C_SDA, scl=I2C_SCL)
    wdt = WDT(timeout=WDT_HARDWARE_MS) if USAR_WDT_HARDWARE else None
    apagarFoco()

    ultima_potencia = ticks_ms()
    ultimo_sensado = ticks_ms()
    data_out = ustruct.pack('<f', float(sensarAgua()))

    while True:
        ahora = ticks_ms()
        if wdt:
            wdt.feed()

        if ticks_diff(ahora, ultimo_sensado) >= PERIODO_SENSADO_MS:
            data_out = ustruct.pack('<f', float(sensarAgua()))
            ultimo_sensado = ahora

        if i2c.waitForRdReq(timeout=0):
            i2c.write(data_out)

        if i2c.rxBufferCount() >= 4:
            rcv = i2c.read()
            if len(rcv) % 4 == 0:
                power = ustruct.unpack('<f', rcv[-4:])[0]
                if power == power and 0 <= power <= 100:
                    aplicarPotencia(power)
                    ultima_potencia = ahora

        if foco_activo and ticks_diff(ahora, ultima_potencia) > WATCHDOG_MS:
            apagarFoco()

        sleep_ms(1)


if __name__ == '__main__':
    main()
