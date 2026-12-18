# Clasificación de piezas por color y figura en una banda transportadora

Una cámara vigila una **banda transportadora**. Cuando una pieza llega a la zona de inspección, la laptop **frena la banda**, espera a que la imagen esté quieta, toma la foto y clasifica la pieza por **color** (rojo, verde, azul) y por **figura** (cuadrado, rectángulo, triángulo, círculo). Después la banda sigue.

Todo con procesamiento de imágenes clásico en **OpenCV**, sin redes neuronales. La banda la mueve una **ESP32** con MicroPython que recibe órdenes por serial.

Práctica de Sistemas de Visión Artificial, Ingeniería Mecatrónica, IPN UPIIH.

<p align="center">
  <img src="docs/capturas/montaje/rojo_cuadrado.jpg" width="24%" alt="Montaje: la cámara sobre la banda y en la laptop el letrero ROJO - CUADRADO"/>
  <img src="docs/capturas/montaje/azul_cuadrado.jpg" width="24%" alt="Montaje con un cuadrado azul en la banda"/>
  <img src="docs/capturas/montaje/verde_triangulo.jpg" width="24%" alt="Montaje con un triángulo verde detectado"/>
  <img src="docs/capturas/montaje/verde_rectangulo.jpg" width="24%" alt="Prisma verde en la zona de inspección"/>
</p>
<p align="center"><sub>El sistema funcionando en vivo: la cámara sobre la banda, la ESP32 en la protoboard y en la laptop el color y la figura detectados.</sub></p>

## Cómo funciona

```
 cámara ──► laptop (Python + OpenCV) ──serial──► ESP32 ──► TB6612FNG ──► motor de la banda
               │
               └─ pieza en la zona → parar → imagen quieta → foto → clasificar → avanzar
```

1. **Limpiar:** filtro de mediana 5×5 y Gaussiano 3×3.
2. **Quitar la banda:** la banda es negra, así que se mide la **croma** (max(B,G,R) − min(B,G,R)) de la banda vacía y solo cuenta como pieza lo que tiene más color que ella. Con eso también desaparecen los reflejos blancos de las barras.
3. **Segmentar por color:** BGR → HSV y `inRange` por color; el rojo usa dos rangos porque está en los dos extremos del tono.
4. **Morfología:** apertura en cada máscara y filtros por área, solidez y piezas cortadas en la orilla.
5. **Cara de arriba:** la cámara ve también los lados y la sombra de la pieza, que son más oscuros. Se conserva solo la parte más brillante, y así un cuadrado ya no parece rectángulo.
6. **Figura:** gana la envolvente mínima que mejor llena la pieza (`minAreaRect`, `minEnclosingTriangle` o `minEnclosingCircle`). Es invariante a la rotación y no depende de contar vértices.
7. **Cuadrado o rectángulo:** se compara lado largo ÷ lado corto con un límite que se calibra con tus propias piezas.
8. **Resultado:** contorno, centroide con momentos, etiqueta e imagen segmentada con `bitwise_and`.

<p align="center">
  <img src="docs/capturas/pasos_1.jpg" width="80%" alt="Máscaras de rojo, verde y azul y bordes de Canny para una pieza roja"/>
</p>

Solo la máscara del color correcto contiene la pieza; los bordes de Canny, en cambio, responden a todo lo que hay en la mesa. Por eso se segmenta primero por color.

<p align="center">
  <img src="docs/capturas/fondo_quieto.jpg" width="24%" alt="Banda vacía usada para medir la croma del fondo"/>
  <img src="docs/capturas/segmentada_1.jpg" width="24%" alt="Imagen segmentada: rectángulo rojo"/>
  <img src="docs/capturas/segmentada_5.jpg" width="24%" alt="Imagen segmentada: triángulo azul"/>
  <img src="docs/capturas/segmentada_12.jpg" width="24%" alt="Imagen segmentada: círculo azul"/>
</p>
<p align="center"><sub>La banda vacía con la que se calibra el fondo y tres imágenes segmentadas: todo en negro excepto la pieza.</sub></p>

## Resultados

En la sesión final se guardaron 21 capturas. **Las 17 piezas que el programa clasificó quedaron con el color y la figura correctos.** En 3 la pieza estaba fuera de la zona o en la orilla de la banda cuando se tomó la foto, y en 1 no había pieza. Es decir, 17 de 20 piezas se clasificaron al primer paso, sin errores de color ni de figura: lo que falta afinar es la sincronización entre el frenado y la foto.

### Las 17 piezas clasificadas

Cada captura lleva el contorno, el centroide, la etiqueta y, entre paréntesis, la razón lado largo ÷ lado corto.

<p align="center">
  <img src="docs/capturas/resultado_1.jpg" width="24%" alt="Resultado 1"/>
  <img src="docs/capturas/resultado_8.jpg" width="24%" alt="Resultado 8"/>
  <img src="docs/capturas/resultado_3.jpg" width="24%" alt="Resultado 3"/>
  <img src="docs/capturas/resultado_19.jpg" width="24%" alt="Resultado 19"/>
</p>
<p align="center">
  <img src="docs/capturas/resultado_13.jpg" width="24%" alt="Resultado 13"/>
  <img src="docs/capturas/resultado_2.jpg" width="24%" alt="Resultado 2"/>
  <img src="docs/capturas/resultado_6.jpg" width="24%" alt="Resultado 6"/>
  <img src="docs/capturas/resultado_17.jpg" width="24%" alt="Resultado 17"/>
</p>
<p align="center">
  <img src="docs/capturas/resultado_10.jpg" width="24%" alt="Resultado 10"/>
  <img src="docs/capturas/resultado_20.jpg" width="24%" alt="Resultado 20"/>
  <img src="docs/capturas/resultado_16.jpg" width="24%" alt="Resultado 16"/>
  <img src="docs/capturas/resultado_7.jpg" width="24%" alt="Resultado 7"/>
</p>
<p align="center">
  <img src="docs/capturas/resultado_18.jpg" width="24%" alt="Resultado 18"/>
  <img src="docs/capturas/resultado_11.jpg" width="24%" alt="Resultado 11"/>
  <img src="docs/capturas/resultado_21.jpg" width="24%" alt="Resultado 21"/>
  <img src="docs/capturas/resultado_5.jpg" width="24%" alt="Resultado 5"/>
</p>
<p align="center">
  <img src="docs/capturas/resultado_12.jpg" width="24%" alt="Resultado 12"/>
</p>

Las primeras versiones usaban una banda con partes rojizas y casi todo salía como color "Otro". Cambiar a una banda negra y separar por croma fue lo que lo resolvió.

## Archivos

| Archivo | Qué es |
|---|---|
| [`practica.py`](practica.py) | Programa principal: calibración guiada, control de la banda y clasificación |
| [`control_banda_esp32/main.py`](control_banda_esp32/main.py) | MicroPython de la ESP32: `A` avanzar, `P` parar, `0` a `9` velocidad |
| [`calibracion.json`](calibracion.json) | Esquinas de la banda, exposición, umbrales y zona de inspección |
| [`docs/`](docs) | Reporte técnico y capturas |

## Cómo correrlo

1. `pip install -r requirements.txt`
2. Graba `control_banda_esp32/main.py` en la ESP32 (por ejemplo con Thonny) y cambia `PUERTO` en `practica.py` al puerto de tu placa.
3. Con la banda vacía corre `python practica.py`. La primera vez hace una **calibración guiada** (tecla `c`): cuatro clics en las esquinas de la banda, medición de la banda vacía, tu cuadrado y tu rectángulo para fijar el límite, y la zona de inspección.
4. Pon las piezas en la banda.

Teclas: `v` ver máscaras y Canny · `p` pausa · `g` guardar captura · `q` o `Esc` salir y apagar la banda.

**Conexiones:** ESP32 3V3 → VCC y STBY · GPIO 26 → PWMA · GPIO 27 → AIN1 · GPIO 14 → AIN2 · GND común · fuente → VM · motor → AO1 y AO2.

## Documentación

El [reporte técnico](docs/reporte_clasificacion_banda.pdf) explica el espacio HSV, la croma, los filtros, la morfología, los descriptores de forma, la evolución del sistema y la tabla de resultados.

Estas mismas ideas (separar el fondo, región de interés, calibrar con piezas conocidas y esperar una imagen estable) las usé después en el robot futbolista [STRIKER-15](https://github.com/JosuePacheco05/striker-15-).
