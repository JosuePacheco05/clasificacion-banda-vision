# Clasificación de piezas por color y figura en una banda transportadora

Una webcam vigila una banda transportadora. Cuando una pieza llega a la zona de inspección, la laptop frena la banda, espera a que la imagen esté quieta, toma la foto y clasifica la pieza por color (rojo, verde, azul) y figura (cuadrado, rectángulo, triángulo, círculo) con OpenCV, sin redes neuronales. La banda la mueve una ESP32 con MicroPython que recibe órdenes por serial.

Práctica de Sistemas de Visión Artificial, Ingeniería Mecatrónica, IPN UPIIH. Proyecto individual.

<p align="center">
  <img src="docs/capturas/montaje/rojo_cuadrado.jpg" width="32%" alt="Montaje: la cámara sobre la banda y en la laptop el letrero ROJO - CUADRADO"/>
  <img src="docs/capturas/segmentada_5.jpg" width="32%" alt="Imagen segmentada: triángulo azul"/>
  <img src="docs/capturas/resultado_1.jpg" width="32%" alt="Resultado con contorno, centroide y etiqueta"/>
</p>

<p align="center">
  <a href="docs/video.mp4"><img src="docs/video_portada.jpg" width="35%" alt="La banda clasificando piezas"/></a>
  <br><sub>▶ Video en funcionamiento</sub>
</p>

```
 webcam ──► laptop (Python + OpenCV) ──serial──► ESP32 ──► TB6612FNG ──► motor de la banda
               │
               └─ pieza en la zona → parar → imagen quieta → foto → clasificar → avanzar
```

## Requisitos

**Hardware**

- Banda transportadora con motor de CD y **banda negra** (el programa separa las piezas del fondo por croma)
- ESP32 y driver TB6612FNG, con fuente para el motor (máximo 13.5 V en VM)
- Webcam USB fija arriba de la banda
- Piezas de colores rojo, verde y azul

**Software**

- Python 3 con OpenCV, NumPy y pySerial:
  ```
  pip install -r requirements.txt
  ```
- MicroPython en la ESP32 y [Thonny](https://thonny.org) para grabar `main.py`

## Conexiones

| ESP32 | TB6612FNG |
|---|---|
| 3V3 | VCC y STBY |
| GPIO 26 | PWMA (velocidad) |
| GPIO 27 | AIN1 |
| GPIO 14 | AIN2 |
| GND | GND, común con la fuente |

La fuente va a VM y GND, y el motor a AO1 y AO2.

## Cómo correrlo

1. Graba `control_banda_esp32/main.py` en la ESP32 con el nombre `main.py` (en Thonny: *Archivo > Guardar como > Dispositivo MicroPython*) y cierra Thonny.
2. En `practica.py` cambia `PUERTO` al puerto de la ESP32 y `CAMARA` al número de la webcam (0 suele ser la de la laptop).
3. Con la banda **vacía**, corre:
   ```
   python practica.py
   ```
4. La primera vez hace una calibración guiada (o en cualquier momento con la tecla `c`):
   1. clic en las 4 esquinas de la banda; solo ahí se buscan piezas;
   2. ajuste de la exposición de la cámara y medición de la banda vacía (quieta y unos 3 s en movimiento);
   3. tu cuadrado y tu rectángulo, para fijar dónde termina uno y empieza el otro;
   4. la zona amarilla: donde la banda frena y se toma la foto.

   Todo se guarda en `calibracion.json`.
5. Pon las piezas en la banda. Cada foto queda 5 s en pantalla con el color, la figura y la razón lado largo ÷ lado corto; luego la banda sigue.

**Teclas:** `c` calibrar todo · `f` medir otra vez la banda vacía · `z` esquinas · `a` zona amarilla · `p` pausa · `v` ver los pasos (máscaras y Canny) · `g` guardar captura · `r` reiniciar el conteo · `q` o `Esc` salir (la banda se apaga).

## Órdenes de la laptop a la ESP32

Un carácter por USB:

| Carácter | Acción |
|---|---|
| `A` | Avanzar |
| `P` | Parar (freno corto: AIN1 = AIN2 = 1) |
| `1` a `9` | Velocidad 10 % a 90 % |
| `0` | Velocidad 100 % |

## Configuración

Al inicio de `practica.py`:

| Variable | Para qué |
|---|---|
| `CAMARA`, `PUERTO` | Webcam y puerto de la ESP32 |
| `VELOCIDAD`, `VELOCIDAD_LENTA` | % de la banda sin piezas y cuando ya se ve una |
| `AREA_MINIMA` | Contornos más chicos se ignoran (ruido) |
| `TIEMPO_PARADA` | Segundos que la banda se queda parada mostrando el resultado |
| `SOLIDEZ_MINIMA` | Descarta manchas irregulares (mano, sombra, reflejo) |
| `rangos` | Rangos HSV de cada color (el rojo usa dos) |

En `control_banda_esp32/main.py`, `INVERTIR_GIRO` cambia el sentido de la banda.

## Resultados

En la sesión final, las 17 piezas que el programa clasificó quedaron con el color y la figura correctos. Otras 3 no se clasificaron porque la foto se tomó con la pieza fuera de la zona o en la orilla: lo que falta afinar es la sincronización entre el frenado y la foto. Las capturas están en `docs/capturas/`.

## Si algo no funciona

- **Casi todo sale como pieza o como color "Otro":** la banda no es lo bastante oscura o cambió la luz; vuelve a medir la banda vacía con `f`.
- **Cuadrados detectados como rectángulos:** repite el paso del cuadrado y el rectángulo en la calibración, con tus piezas.
- **`could not open port`:** Thonny o el monitor serie siguen conectados a la ESP32.
- **La banda avanza al revés:** `INVERTIR_GIRO = True` o intercambia AO1 y AO2.

## Estructura

```
practica.py                    calibración guiada, control de la banda y clasificación
control_banda_esp32/main.py    MicroPython de la ESP32: recibe órdenes y mueve el motor
calibracion.json               esquinas, exposición, umbrales y zona de inspección
requirements.txt
docs/                          reporte técnico y capturas
```

## Documentación

El [reporte técnico](docs/reporte_clasificacion_banda.pdf) explica el espacio HSV, la croma, los filtros, la morfología, los descriptores de forma, cómo evolucionó el sistema y la tabla de resultados.
