#!/usr/bin/env bash
# ## ############################################################
#
# instalar.sh
#
# Author:  Pérez Morales Daniela
# License: MIT
# Date:    2026.11.21
#
#
# ## ############################################################

set -euo pipefail

NOMBRE="invernadero"
DIR_INSTALACION="/opt/${NOMBRE}"
USUARIO="${NOMBRE}"
SERVICIO="/etc/systemd/system/${NOMBRE}.service"
PUERTO=8080
DIR_FUENTE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

ARCHIVOS_PY=(invernadero.py server.py control.py hardware.py PID.py
             almacenamiento.py validacion.py picoI2C.py
             sensorTemperatura1_Wire.py ventilador.py bombaAgua.py)

REINICIO_NECESARIO=0

info()  { echo -e "\e[1;32m[+]\e[0m $*"; }
aviso() { echo -e "\e[1;33m[!]\e[0m $*"; }
error() { echo -e "\e[1;31m[x]\e[0m $*" >&2; exit 1; }

[[ $EUID -eq 0 ]] || error "Ejecute el script con sudo:  sudo bash $0"

for f in "${ARCHIVOS_PY[@]}" static/index.html static/chart.min.js; do
    [[ -f "${DIR_FUENTE}/${f}" ]] || error "Falta el archivo ${f} en ${DIR_FUENTE}"
done

MODELO="$(tr -d '\0' < /proc/device-tree/model 2>/dev/null || echo 'desconocido')"
info "Equipo detectado: ${MODELO}"

if [[ -f /boot/firmware/config.txt ]]; then
    CONFIG_TXT=/boot/firmware/config.txt
else
    CONFIG_TXT=/boot/config.txt
fi

info "Actualizando índice de paquetes..."
apt-get update -y

PAQUETES=(python3 python3-smbus2 i2c-tools)
# La Raspberry Pi 5 no es compatible con RPi.GPIO clásico; se usa rpi-lgpio,
# que ofrece la misma API (import RPi.GPIO) sin cambiar el código.
if [[ "${MODELO}" == *"Raspberry Pi 5"* ]]; then
    apt-get remove -y python3-rpi.gpio || true
    PAQUETES+=(python3-rpi-lgpio)
else
    PAQUETES+=(python3-rpi.gpio)
fi

info "Instalando dependencias: ${PAQUETES[*]}"
DEBIAN_FRONTEND=noninteractive apt-get install -y "${PAQUETES[@]}"

habilitar_linea() {   # agrega una línea a config.txt si no existe
    local linea="$1"
    if ! grep -qE "^[[:space:]]*${linea}" "${CONFIG_TXT}"; then
        echo "${linea}" >> "${CONFIG_TXT}"
        REINICIO_NECESARIO=1
    fi
}

info "Habilitando I2C (comunicación con la Pico)..."
if command -v raspi-config >/dev/null; then
    raspi-config nonint do_i2c 0
fi
habilitar_linea "dtparam=i2c_arm=on"
grep -q "^i2c-dev" /etc/modules || echo "i2c-dev" >> /etc/modules
modprobe i2c-dev || true

info "Habilitando 1-Wire (sensores DS18B20 en GPIO4)..."
if command -v raspi-config >/dev/null; then
    raspi-config nonint do_onewire 0
fi
habilitar_linea "dtoverlay=w1-gpio"
modprobe w1-gpio 2>/dev/null || true
modprobe w1-therm 2>/dev/null || true
[[ -d /sys/bus/w1/devices ]] || REINICIO_NECESARIO=1

if ! id "${USUARIO}" >/dev/null 2>&1; then
    info "Creando usuario de servicio '${USUARIO}'..."
    useradd --system --no-create-home --shell /usr/sbin/nologin "${USUARIO}"
fi
for grupo in gpio i2c; do
    getent group "${grupo}" >/dev/null || groupadd --system "${grupo}"
    usermod -aG "${grupo}" "${USUARIO}"
done

systemctl stop "${NOMBRE}.service" 2>/dev/null || true

info "Copiando el proyecto a ${DIR_INSTALACION}..."
install -d -m 755 "${DIR_INSTALACION}" "${DIR_INSTALACION}/static"
for f in "${ARCHIVOS_PY[@]}"; do
    install -m 644 "${DIR_FUENTE}/${f}" "${DIR_INSTALACION}/${f}"
done
install -m 644 "${DIR_FUENTE}"/static/* "${DIR_INSTALACION}/static/"

info "Compilando el código Python a bytecode..."
python3 -m compileall -q "${DIR_INSTALACION}" \
    || error "Error de compilación: revise la sintaxis del código"

chown -R "${USUARIO}:${USUARIO}" "${DIR_INSTALACION}"

info "Configurando servicio systemd..."
cat > "${SERVICIO}" <<EOF
[Unit]
Description=Control de Invernadero (PID + servidor web en puerto ${PUERTO})
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=${USUARIO}
Group=${USUARIO}
SupplementaryGroups=gpio i2c
WorkingDirectory=${DIR_INSTALACION}
ExecStart=/usr/bin/python3 -u ${DIR_INSTALACION}/invernadero.py
Restart=on-failure
RestartSec=5
KillSignal=SIGTERM
TimeoutStopSec=15

[Install]
WantedBy=multi-user.target
EOF

systemctl daemon-reload
systemctl enable "${NOMBRE}.service"

IP="$(hostname -I 2>/dev/null | awk '{print $1}')"
echo
info "Instalación completada."
echo "    Interfaz web:   http://${IP:-<IP de la Raspberry>}:${PUERTO}"
echo "    Estado:         sudo systemctl status ${NOMBRE}"
echo "    Registros:      sudo journalctl -u ${NOMBRE} -f"
echo

if [[ ${REINICIO_NECESARIO} -eq 1 ]]; then
    aviso "Se habilitaron I2C/1-Wire: es necesario reiniciar para activarlos."
    aviso "El servicio arrancará automáticamente después del reinicio."
    read -r -t 30 -p "¿Reiniciar ahora? [S/n] " resp || resp="s"
    if [[ ! "${resp}" =~ ^[Nn]$ ]]; then
        reboot
    fi
else
    systemctl restart "${NOMBRE}.service"
    info "Servicio iniciado."
fi
