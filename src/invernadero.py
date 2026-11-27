# ## ############################################################
#
# invernadero.py
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

import signal
import threading
import server
from control import Controlador


def main():
    controlador = Controlador()
    servidor = server.crear_servidor(controlador)
    hilo_control = threading.Thread(target=controlador.ejecutar, name="control")
    hilo_web = threading.Thread(target=servidor.serve_forever, name="web", daemon=True)
    hilo_control.start()
    hilo_web.start()
    signal.signal(signal.SIGTERM, lambda *args: controlador.detener.set())
    print(f"Invernadero en marcha: http://<IP de la Raspberry>:{server.PUERTO}")
    for aviso in controlador.hw.avisos:
        print("Aviso:", aviso)
    try:
        while not controlador.detener.is_set():
            controlador.detener.wait(1)
    except KeyboardInterrupt:
        pass
    print("Deteniendo: foco, ventiladores y bomba apagados")
    controlador.detener.set()
    servidor.shutdown()
    servidor.server_close()
    hilo_control.join(timeout=10)


if __name__ == "__main__":
    main()
