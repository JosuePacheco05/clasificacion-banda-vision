# Control de la banda transportadora con ESP32 + driver TB6612FNG (MicroPython)
# Recibe por USB (desde pySerial en la laptop):
#   'A' -> avanzar (motor encendido)
#   'P' -> parar   (motor detenido)
#   '1'..'9' -> velocidad 10 %..90 %   '0' -> 100 %   (la manda practica.py al arrancar)
# Guarda este archivo en la ESP32 con el nombre main.py
# (Thonny: Archivo > Guardar como > Dispositivo MicroPython)
#
# Conexiones:
#   ESP32 3V3  -> VCC y STBY del TB6612
#   ESP32 GPIO 26 -> PWMA (velocidad)
#   ESP32 GPIO 27 -> AIN1
#   ESP32 GPIO 14 -> AIN2
#   ESP32 GND  -> GND del TB6612 (tierra común con la fuente)
#   Fuente +   -> VM (máx 13.5 V)   Fuente - -> GND
#   Motor      -> AO1 y AO2

import sys
from machine import Pin, PWM

VELOCIDAD = 20           # % de velocidad inicial (la laptop la puede cambiar con un dígito)
INVERTIR_GIRO = False    # True si la banda avanza al revés (o intercambia los cables AO1/AO2)

pwm = PWM(Pin(26), freq=1000, duty_u16=0)
ain1 = Pin(27, Pin.OUT, value=0)
ain2 = Pin(14, Pin.OUT, value=0)
led = Pin(2, Pin.OUT, value=0)     # LED azul de la placa: encendido = banda avanzando


andando = False


def banda(encender):
    global andando
    andando = encender
    if encender:
        ain1.value(0 if INVERTIR_GIRO else 1)
        ain2.value(1 if INVERTIR_GIRO else 0)
        pwm.duty_u16(int(65535 * VELOCIDAD / 100))
    else:
        pwm.duty_u16(0)          # sin pulso de velocidad
        ain1.value(1)            # AIN1 = AIN2 = 1 -> freno corto: la banda se detiene en seco
        ain2.value(1)
    led.value(1 if encender else 0)


banda(False)                     # arranca con la banda detenida (seguridad)
print("Banda lista")

while True:
    c = sys.stdin.read(1)        # espera una letra desde la laptop
    if c == "A":
        banda(True)
        print("Banda avanzando")
    elif c == "P":
        banda(False)
        print("Banda detenida")
    elif c and c in "0123456789":
        VELOCIDAD = 100 if c == "0" else int(c) * 10
        if andando:
            banda(True)          # aplica la nueva velocidad sin detenerse
        print("Velocidad", VELOCIDAD, "%")
