# ==========================================================
#  Práctica: Detección de colores y figuras en banda transportadora
#  Sistemas de Visión Artificial - Josué Pacheco
#
#  Pasos: tomar foto -> limpiar -> separar las piezas de la banda negra -> segmentar por color -> clasificar
#  Colores: rojo, verde, azul     Figuras: triángulo, cuadrado, rectángulo, círculo
#  Sin redes neuronales: solo procesamiento digital de imágenes
#
#  Teclas: c calibrar todo | f banda vacía otra vez | z esquinas de la banda | a zona amarilla
#          p pausa | v ver pasos | g guardar captura | r reiniciar conteo | q o Esc salir (en cualquier ventana)
# ==========================================================

import cv2                         # OpenCV: procesamiento de imágenes
import numpy as np                 # Para manejar matrices (kernels, rangos)
import serial                      # pySerial: comunicación con la ESP32
import time
import json
import os

# ---------- Configuración ----------
CAMARA = 1                 # cámara web USB (0 es la de la laptop)
PUERTO = "COM4"            # puerto de la ESP32
VELOCIDAD = 50             # velocidad normal de la banda en % (cuando no hay piezas a la vista)
VELOCIDAD_LENTA =40      # velocidad cuando ya se ve una pieza: llega despacio y frena justo en la zona amarilla
AREA_MINIMA = 1500         # contornos más chicos se consideran ruido
CUADROS_FONDO = 45         # cuadros (~3 s) para aprender la banda vacía en movimiento
TIEMPO_PARADA = 5          # segundos que se queda detenida la banda mostrando el resultado
SOLIDEZ_MINIMA = 0.8       # área / área del casco convexo (manchas irregulares se descartan)
UMBRAL_RECTANGULO = 1.25   # lado largo / lado corto: arriba de esto es rectángulo (la calibración lo ajusta)

kernel = np.ones((5, 5), np.uint8)
carpeta = os.path.dirname(os.path.abspath(__file__))
carpeta_fotos = os.path.join(carpeta, "fotos_piezas")
archivo_cal = os.path.join(carpeta, "calibracion.json")

# Rangos HSV de cada color [H, S, V]. Con la banda negra ya no hay que esquivar el rojo de la banda.
# El rojo está en los dos extremos de H (0-10 y 165-180), por eso cada color es una lista de rangos.
rangos = {
    "Rojo":  [[[0, 35, 60], [10, 255, 255]], [[165, 35, 60], [180, 255, 255]]],
    "Verde": [[[35, 35, 60], [88, 255, 255]]],
    "Azul":  [[[89, 35, 60], [130, 255, 255]]],
}
colores_dibujo = {"Rojo": (0, 0, 255), "Verde": (0, 200, 0), "Azul": (255, 90, 0)}


# ---------- 1. Comunicación con la banda (ESP32) ----------
class Banda:
    def __init__(self):
        self.vel = None
        try:
            self.esp = serial.Serial()
            self.esp.port, self.esp.baudrate, self.esp.timeout = PUERTO, 115200, 1
            self.esp.dtr = self.esp.rts = False      # para que la ESP32 no se reinicie al conectar
            self.esp.open()
            time.sleep(2)
            print("ESP32 conectada en", PUERTO)
        except serial.SerialException:
            self.esp = None
            print("No se encontró la ESP32 en", PUERTO, "-> se trabaja sin banda")

    def enviar(self, letra):
        if self.esp:
            self.esp.write(letra.encode())
            print("ESP32:", self.esp.readline().decode(errors="ignore").strip())

    def encender(self):
        self.enviar("A")

    def apagar(self):
        self.enviar("P")

    def velocidad(self, porcentaje):
        if porcentaje != self.vel:                   # solo se manda cuando cambia
            self.vel = porcentaje
            self.enviar("0" if porcentaje >= 100 else str(max(1, porcentaje // 10)))   # 1..9 = 10..90 %, 0 = 100 %


# ---------- 2. Limpiar la imagen ----------
def limpiar(imagen):
    imagen = cv2.medianBlur(imagen, 5)               # mediana: quita ruido sal y pimienta
    return cv2.GaussianBlur(imagen, (3, 3), 0)       # gaussiano chico: suaviza sin borrar las orillas


def croma(imagen):
    # Qué tan "de color" es cada pixel: max(B, G, R) - min(B, G, R).
    # La banda negra y los reflejos blancos tienen croma baja; las piezas de color, alta.
    return imagen.max(axis=2) - imagen.min(axis=2)


# ---------- 3. Segmentar por color ----------
def segmentar(imagen, cal, mascara_banda):
    limpia = limpiar(imagen)
    hsv = cv2.cvtColor(limpia, cv2.COLOR_BGR2HSV)
    bordes = cv2.Canny(cv2.cvtColor(limpia, cv2.COLOR_BGR2GRAY), 50, 150)
    de_color = np.where(croma(limpia) > cal["umbral_croma"], 255, 0).astype(np.uint8)
    de_color = cv2.bitwise_and(de_color, mascara_banda)              # solo dentro de la banda
    mascaras = {}
    for nombre, lista in rangos.items():                             # una máscara por cada color
        mascara = np.zeros(mascara_banda.shape, np.uint8)
        for bajo, alto in lista:                                     # (el rojo tiene dos rangos)
            mascara = cv2.bitwise_or(mascara, cv2.inRange(hsv, np.array(bajo), np.array(alto)))
        mascara = cv2.bitwise_and(mascara, de_color)                 # quita la banda negra y los reflejos
        mascara = cv2.morphologyEx(mascara, cv2.MORPH_OPEN, kernel)  # erosión + dilatación: quita puntos sueltos
        mascaras[nombre] = mascara
    return mascaras, bordes, hsv


def cara_superior(contorno, hsv):
    # La cámara ve la cara de arriba de la pieza (muy iluminada) y un poco de las caras de los lados
    # y su sombra (más oscuras). Para medir bien la figura solo se queda la parte más brillante.
    x, y, w, h = cv2.boundingRect(contorno)
    mancha = np.zeros((h, w), np.uint8)
    desplazamiento = np.array([x, y], np.int32)
    cv2.drawContours(mancha, [contorno - desplazamiento], -1, 255, -1)
    brillo = hsv[y:y + h, x:x + w, 2]
    limite = 0.8 * np.percentile(brillo[mancha > 0], 95)
    cara = np.where((brillo >= limite) & (mancha > 0), 255, 0).astype(np.uint8)
    cara = cv2.morphologyEx(cara, cv2.MORPH_OPEN, kernel)
    cara = cv2.morphologyEx(cara, cv2.MORPH_CLOSE, kernel, iterations=2)    # rellena huecos
    contornos, _ = cv2.findContours(cara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contornos:
        return contorno
    return max(contornos, key=cv2.contourArea) + desplazamiento


# ---------- 4. Clasificar la figura ----------
def figura(contorno, umbral_rectangulo):
    area = cv2.contourArea(contorno)
    # ¿Qué tanto llena la pieza a la figura más pequeña que la encierra?
    (cx, cy), (w, h), angulo = cv2.minAreaRect(contorno)
    aspecto = max(w, h) / max(min(w, h), 1)
    llena_rectangulo = area / max(w * h, 1)
    _, triangulo = cv2.minEnclosingTriangle(contorno)
    llena_triangulo = area / max(cv2.contourArea(triangulo), 1)
    _, radio = cv2.minEnclosingCircle(contorno)
    llena_circulo = area / (np.pi * radio ** 2)
    mejor = max(llena_rectangulo, llena_triangulo, llena_circulo)
    if mejor < 0.65:
        return "Desconocida", aspecto
    if mejor == llena_circulo:
        return "Circulo", aspecto
    if mejor == llena_triangulo:
        return "Triangulo", aspecto
    if aspecto > umbral_rectangulo:                   # un lado más largo que el otro
        return "Rectangulo", aspecto
    return "Cuadrado", aspecto


# ---------- 5. Detectar piezas sobre la banda ----------
def detectar(frame, cal, mascara_banda):
    mascaras, bordes, hsv = segmentar(frame, cal, mascara_banda)
    area_banda = cv2.countNonZero(mascara_banda)
    orilla = cv2.subtract(mascara_banda, cv2.erode(mascara_banda, kernel))   # línea en la orilla de la banda
    piezas = []
    mascara_piezas = np.zeros(mascara_banda.shape, np.uint8)
    for nombre, mascara in mascaras.items():                        # recorre cada color
        contornos, _ = cv2.findContours(mascara, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for c in contornos:                                         # recorre cada contorno de ese color
            area = cv2.contourArea(c)
            if area < AREA_MINIMA or area > 0.4 * area_banda:
                continue                                            # ruido o algo demasiado grande
            x, y, w, h = cv2.boundingRect(c)
            if cv2.countNonZero(cv2.bitwise_and(orilla[y:y + h, x:x + w], mascara[y:y + h, x:x + w])) > 0:
                continue                                            # pieza cortada en la orilla
            c = cara_superior(c, hsv)
            area = cv2.contourArea(c)
            if area < AREA_MINIMA / 2 or area / max(cv2.contourArea(cv2.convexHull(c)), 1) < SOLIDEZ_MINIMA:
                continue                                            # forma irregular (mano, sombra, reflejo)
            (_, (rw, rh), _) = cv2.minAreaRect(c)
            if max(rw, rh) > 3 * max(min(rw, rh), 1):
                continue                                            # tira muy alargada
            m = cv2.moments(c)                                      # centroide con momentos
            centro = (int(m["m10"] / m["m00"]), int(m["m01"] / m["m00"]))
            nombre_figura, aspecto = figura(c, cal["umbral_rectangulo"])
            piezas.append({"color": nombre, "figura": nombre_figura, "aspecto": aspecto, "area": area,
                           "contorno": c, "centro": centro})
            cv2.drawContours(mascara_piezas, [c], -1, 255, -1)

    # imagen segmentada: todo en negro y solo las piezas a color
    segmentada = cv2.bitwise_and(frame, frame, mask=mascara_piezas)
    pasos = [mascaras["Rojo"], mascaras["Verde"], mascaras["Azul"], bordes]
    return piezas, segmentada, pasos


def texto(imagen, letrero, y, color=(0, 255, 255), escala=0.6):
    cv2.putText(imagen, letrero, (10, y), cv2.FONT_HERSHEY_SIMPLEX, escala, (0, 0, 0), 4)   # borde negro para leer
    cv2.putText(imagen, letrero, (10, y), cv2.FONT_HERSHEY_SIMPLEX, escala, color, 2)


def dibujar(imagen, piezas):
    for p in piezas:
        col = colores_dibujo[p["color"]]
        cv2.drawContours(imagen, [p["contorno"]], -1, col, 2)
        cv2.circle(imagen, p["centro"], 4, (255, 255, 255), -1)
        x, y, _, _ = cv2.boundingRect(p["contorno"])
        cv2.putText(imagen, f'{p["color"]} {p["figura"]} ({p["aspecto"]:.2f})', (x, max(y - 8, 15)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, col, 2)


def salir_si_pide(tecla):
    # q o Esc en cualquier ventana (también en la calibración): se sale y la banda se apaga
    if tecla in (ord("q"), 27):
        print("Saliendo...")
        raise SystemExit


def dentro(punto, franja):
    return franja[0] <= punto[0] <= franja[2] and franja[1] <= punto[1] <= franja[3]


def foto_quieta(cap, mascara_banda):
    # Espera a que la banda y la pieza dejen de moverse (imagen estable) antes de tomar la foto.
    # Así no sale barrida y la figura se mide bien, sin importar la velocidad.
    anterior, quietos, inicio = None, 0, time.time()
    while time.time() - inicio < 2.0:
        ret, f = cap.read()
        gris = cv2.cvtColor(f, cv2.COLOR_BGR2GRAY)
        if anterior is not None:
            cambio = cv2.mean(cv2.absdiff(gris, anterior), mask=mascara_banda)[0]
            quietos = quietos + 1 if cambio < 3 else 0
            if quietos >= 3:                           # 3 cuadros seguidos sin movimiento
                break
        anterior = gris
    return f


# ---------- 6. Calibración ----------
def guardar_cal(cal):
    json.dump(cal, open(archivo_cal, "w"), indent=2)


def cargar_cal():
    if os.path.exists(archivo_cal):
        cal = json.load(open(archivo_cal))
        if cal.get("banda") and cal.get("amarilla"):
            return cal
    return None


def hacer_mascara(cal, forma):
    mascara = np.zeros(forma[:2], np.uint8)
    cv2.fillPoly(mascara, [np.array(cal["banda"], np.int32)], 255)
    return mascara


def poner_exposicion(cap, valor):
    if valor is None:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.75)      # automática
    else:
        cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)      # manual
        cap.set(cv2.CAP_PROP_EXPOSURE, valor)


def marcar_banda(cap, banda, cal):
    # PASO 1: clic en las 4 esquinas de la banda. Solo dentro de ellas se buscan piezas.
    banda.apagar()
    puntos = []

    def clic(evento, x, y, flags, param):
        if evento == cv2.EVENT_LBUTTONDOWN and len(puntos) < 4:
            puntos.append([x, y])
        elif evento == cv2.EVENT_RBUTTONDOWN:
            puntos.clear()

    ventana = "Calibracion 1: esquinas de la banda"
    cv2.namedWindow(ventana)
    cv2.setMouseCallback(ventana, clic)
    print("PASO 1: da clic en las 4 esquinas de la banda (clic derecho borra). "
          "Con + y - cambias la exposición (e = automática). Enter = listo")
    while True:
        ret, frame = cap.read()
        vista = frame.copy()
        for p in puntos:
            cv2.circle(vista, tuple(p), 5, (0, 255, 0), -1)
        if len(puntos) >= 2:
            cv2.polylines(vista, [np.array(puntos, np.int32)], len(puntos) == 4, (0, 255, 0), 2)
        expo = cal["exposicion"] if cal["exposicion"] is not None else "auto"
        texto(vista, f"Esquinas {len(puntos)}/4 - clic der borra - Enter listo", 25)
        texto(vista, f"Exposicion: {expo}  (+ / -  e = auto)  colores vivos, sin blanco quemado", 50)
        cv2.imshow(ventana, vista)
        tecla = cv2.waitKey(30) & 0xFF
        salir_si_pide(tecla)
        if tecla == 13 and len(puntos) == 4:
            break
        elif tecla in (ord("+"), ord("="), ord("-")):
            valor = cal["exposicion"]
            if valor is None:
                valor = int(cap.get(cv2.CAP_PROP_EXPOSURE)) or -6
            valor = min(-1, max(-13, valor + (1 if tecla != ord("-") else -1)))
            cal["exposicion"] = valor
            poner_exposicion(cap, valor)
        elif tecla == ord("e"):
            cal["exposicion"] = None
            poner_exposicion(cap, None)
    cv2.destroyWindow(ventana)
    casco = cv2.convexHull(np.array(puntos, np.int32))          # ordena las esquinas aunque se den en desorden
    cal["banda"] = casco.reshape(-1, 2).tolist()


def aprender_fondo(cap, banda, cal):
    # PASO 2: banda VACÍA. Foto con la banda quieta + ~3 s en movimiento.
    # Se mide qué tanto color tiene la banda negra (croma) para que solo cuente como pieza lo que tenga más color.
    print("Aprendiendo la banda VACÍA (no pongas piezas)...")
    banda.apagar()
    time.sleep(1)
    ret, quieta = cap.read()                           # 1) foto con la banda quieta
    cv2.imwrite(os.path.join(carpeta, "fondo_quieto.jpg"), quieta)
    mascara = hacer_mascara(cal, quieta.shape)
    valores = [croma(limpiar(quieta))[mascara > 0]]
    banda.velocidad(VELOCIDAD)
    banda.encender()
    for k in range(CUADROS_FONDO):                     # 2) ~3 s con la banda en movimiento
        ret, f = cap.read()
        valores.append(croma(limpiar(f))[mascara > 0])
        vista = f.copy()
        cv2.polylines(vista, [np.array(cal["banda"], np.int32)], True, (0, 255, 0), 1)
        texto(vista, f"Aprendiendo banda vacia... {k + 1}/{CUADROS_FONDO}", 25)
        cv2.imshow("Practica", vista)
        salir_si_pide(cv2.waitKey(1) & 0xFF)
    banda.apagar()
    cal["umbral_croma"] = int(max(30, np.percentile(np.concatenate(valores), 99.9) + 8))
    print("Listo. Umbral de color de la banda:", cal["umbral_croma"])


def revisar_fondo(cap, banda, cal):
    # Vista en vivo de lo que el programa cree que es pieza: con la banda vacía debe verse todo NEGRO.
    mascara = None
    banda.encender()
    ventana = "Calibracion 2: revisa la banda vacia"
    print("PASO 2: a la derecha debe verse NEGRO con la banda vacía (si pones una pieza debe salir blanca). "
          "Enter = bien, r = repetir")
    while True:
        ret, f = cap.read()
        if mascara is None:
            mascara = hacer_mascara(cal, f.shape)
        mascaras, _, _ = segmentar(f, cal, mascara)
        todo = np.zeros(mascara.shape, np.uint8)
        for m in mascaras.values():
            todo = cv2.bitwise_or(todo, m)
        vista = f.copy()
        cv2.polylines(vista, [np.array(cal["banda"], np.int32)], True, (0, 255, 0), 1)
        texto(vista, "Derecha en NEGRO = bien. Enter = aceptar, r = repetir", 25)
        cv2.imshow(ventana, np.hstack([vista, cv2.cvtColor(todo, cv2.COLOR_GRAY2BGR)]))
        tecla = cv2.waitKey(1) & 0xFF
        salir_si_pide(tecla)
        if tecla in (13, ord("r")):
            break
    banda.apagar()
    cv2.destroyWindow(ventana)
    return tecla == 13


def medir_aspecto(cap, cal, nombre_figura):
    # Mide lado largo / lado corto de la pieza que pongas (con la banda detenida)
    ventana = "Calibracion 3: figuras"
    mascara = None
    print(f"PASO 3: pon el {nombre_figura} sobre la banda y presiona Enter (s = saltar)")
    while True:
        ret, f = cap.read()
        if mascara is None:
            mascara = hacer_mascara(cal, f.shape)
        piezas, _, _ = detectar(f, cal, mascara)
        vista = f.copy()
        dibujar(vista, piezas)
        texto(vista, f"Pon el {nombre_figura} y presiona Enter (s = saltar)", 25)
        cv2.imshow(ventana, vista)
        tecla = cv2.waitKey(30) & 0xFF
        salir_si_pide(tecla)
        if tecla == 13 and piezas:
            cv2.destroyWindow(ventana)
            return max(piezas, key=lambda p: p["area"])["aspecto"]
        if tecla == ord("s"):
            cv2.destroyWindow(ventana)
            return None


def calibrar_figuras(cap, cal):
    # PASO 3: con tu cuadrado y tu rectángulo se calcula dónde termina uno y empieza el otro
    cuadrado = medir_aspecto(cap, cal, "CUADRADO")
    rectangulo = medir_aspecto(cap, cal, "RECTANGULO") if cuadrado else None
    if cuadrado and rectangulo and rectangulo > cuadrado + 0.1:
        cal["umbral_rectangulo"] = round((cuadrado + rectangulo) / 2, 2)
        print(f"Cuadrado {cuadrado:.2f}, rectángulo {rectangulo:.2f} -> umbral {cal['umbral_rectangulo']}")
    else:
        print("Se queda el umbral de cuadrado/rectángulo en", cal["umbral_rectangulo"])


def marcar_franja(frame, cal):
    # PASO 4: tú marcas la zona amarilla. Cuando el centro de una pieza entra aquí, la banda frena y se toma la foto.
    guia = frame.copy()
    cv2.polylines(guia, [np.array(cal["banda"], np.int32)], True, (0, 255, 0), 1)   # banda como referencia
    while True:
        print("PASO 4: arrastra con el mouse la ZONA AMARILLA (donde se toma la foto) y presiona Enter")
        x, y, w, h = cv2.selectROI("Calibracion 4: zona amarilla", guia, showCrosshair=False)
        cv2.destroyWindow("Calibracion 4: zona amarilla")
        if w > 10 and h > 10:
            return [int(x), int(y), int(x + w), int(y + h)]
        aviso = guia.copy()
        texto(aviso, "Zona vacia. Enter = marcar otra vez, q = salir", 25)
        cv2.imshow("Calibracion 4: zona amarilla", aviso)
        tecla = cv2.waitKey(0) & 0xFF
        cv2.destroyWindow("Calibracion 4: zona amarilla")
        salir_si_pide(tecla)


def calibrar_todo(cap, banda, cal):
    marcar_banda(cap, banda, cal)
    while True:
        aprender_fondo(cap, banda, cal)
        if revisar_fondo(cap, banda, cal):
            break
    calibrar_figuras(cap, cal)
    ret, frame = cap.read()
    cal["amarilla"] = marcar_franja(frame, cal)
    guardar_cal(cal)
    print("Calibración guardada en calibracion.json")


# ---------- Programa principal ----------
def bucle(cap, banda):
    os.makedirs(carpeta_fotos, exist_ok=True)
    ret, frame = cap.read()
    cal = cargar_cal()
    if cal is None:
        cal = {"banda": None, "exposicion": None, "umbral_croma": 30,
               "umbral_rectangulo": UMBRAL_RECTANGULO, "amarilla": None}
        calibrar_todo(cap, banda, cal)
    else:
        print("Calibración cargada (presiona c para calibrar todo de nuevo)")
        poner_exposicion(cap, cal["exposicion"])
        aprender_fondo(cap, banda, cal)        # la luz cambia: cada vez que arranca se mide otra vez la banda vacía
        guardar_cal(cal)
    mascara = hacer_mascara(cal, frame.shape)
    banda.velocidad(VELOCIDAD)
    banda.encender()

    conteo = {}
    i = 0                    # contador de fotos
    pausa = False
    ver_pasos = False
    habia_pieza = False      # para no tomar dos fotos de la misma pieza
    visto = 0                # última vez que se vio una pieza

    while True:
        ret, frame = cap.read()
        if not ret:
            break
        piezas, segmentada, pasos = detectar(frame, cal, mascara)
        franja = cal["amarilla"]
        if piezas:
            visto = time.time()
        if not pausa:                                  # pieza a la vista (o hace menos de 1 s) -> despacio
            banda.velocidad(VELOCIDAD_LENTA if time.time() - visto < 1.0 else VELOCIDAD)

        vista = frame.copy()
        cv2.polylines(vista, [np.array(cal["banda"], np.int32)], True, (0, 255, 0), 1)
        dibujar(vista, piezas)
        cv2.rectangle(vista, tuple(franja[:2]), tuple(franja[2:]), (0, 255, 255), 2)
        texto(vista, "PAUSA" if pausa else f"Fotos: {i}   Banda: {banda.vel}%", 25)
        for k, (nombre, n) in enumerate(sorted(conteo.items())):
            cv2.putText(segmentada, nombre + ": " + str(n), (10, 25 + 24 * k),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, colores_dibujo[nombre.split()[0]], 2)
        cv2.imshow("Practica", vista)
        cv2.imshow("Segmentada", segmentada)
        if ver_pasos:
            cv2.imshow("Mascara Rojo (inRange)", pasos[0])
            cv2.imshow("Mascara Verde (inRange)", pasos[1])
            cv2.imshow("Mascara Azul (inRange)", pasos[2])
            cv2.imshow("Bordes (Canny)", pasos[3])

        # ¿Llegó una pieza nueva a la zona amarilla? -> frenar, esperar a que esté quieta, tomar foto y seguir
        en_franja = [p for p in piezas if dentro(p["centro"], franja)]
        if en_franja and not habia_pieza and not pausa:
            banda.apagar()
            foto = foto_quieta(cap, mascara)
            i += 1
            cv2.imwrite(os.path.join(carpeta_fotos, "pieza_" + str(i) + ".jpg"), foto)
            piezas_foto, segmentada_foto, pasos_foto = detectar(foto, cal, mascara)
            resultado = foto.copy()
            mensaje = "No se reconocio la pieza"
            col = (200, 200, 200)
            if piezas_foto:
                centro_franja = ((franja[0] + franja[2]) / 2, (franja[1] + franja[3]) / 2)
                p = min(piezas_foto, key=lambda p: (p["centro"][0] - centro_franja[0]) ** 2 +
                        (p["centro"][1] - centro_franja[1]) ** 2)                  # la más cercana a la zona
                dibujar(resultado, [p])
                print("Foto", i, ":", p["color"], p["figura"], f"(lado largo/corto = {p['aspecto']:.2f})")
                mensaje = p["color"].upper() + " - " + p["figura"].upper()
                col = colores_dibujo[p["color"]]
                if p["figura"] != "Desconocida":
                    clave = p["color"] + " " + p["figura"]
                    conteo[clave] = conteo.get(clave, 0) + 1
            cv2.imwrite(os.path.join(carpeta_fotos, "resultado_" + str(i) + ".jpg"), resultado)
            cv2.imwrite(os.path.join(carpeta_fotos, "segmentada_" + str(i) + ".jpg"), segmentada_foto)
            cv2.imwrite(os.path.join(carpeta_fotos, "pasos_" + str(i) + ".jpg"), np.hstack(pasos_foto))

            # mostrar el resultado en grande mientras la banda está detenida
            cv2.rectangle(resultado, (0, 0), (resultado.shape[1], 60), (0, 0, 0), -1)
            cv2.putText(resultado, mensaje, (15, 42), cv2.FONT_HERSHEY_SIMPLEX, 1.2, col, 3)
            cv2.imshow("Practica", resultado)
            cv2.imshow("Segmentada", segmentada_foto)
            if cv2.waitKey(int(TIEMPO_PARADA * 1000)) & 0xFF in (ord("q"), 27):   # la banda sigue detenida este tiempo
                break
            banda.encender()
        habia_pieza = len(en_franja) > 0

        tecla = cv2.waitKey(1) & 0xFF
        if tecla == ord("q") or tecla == 27:
            break
        elif tecla == ord("p"):
            pausa = not pausa
            banda.apagar() if pausa else banda.encender()
        elif tecla == ord("c"):                        # calibración completa
            calibrar_todo(cap, banda, cal)
            mascara = hacer_mascara(cal, frame.shape)
            pausa = False
            banda.encender()
        elif tecla == ord("f"):                        # solo la banda vacía
            aprender_fondo(cap, banda, cal)
            guardar_cal(cal)
            pausa = False
            banda.encender()
        elif tecla == ord("z"):                        # esquinas de la banda (y se vuelve a medir la banda vacía)
            marcar_banda(cap, banda, cal)
            aprender_fondo(cap, banda, cal)
            mascara = hacer_mascara(cal, frame.shape)
            guardar_cal(cal)
            pausa = False
            banda.encender()
        elif tecla == ord("a"):                        # solo la zona amarilla
            banda.apagar()
            cal["amarilla"] = marcar_franja(frame, cal)
            guardar_cal(cal)
            if not pausa:
                banda.encender()
        elif tecla == ord("g"):
            nombre = os.path.join(carpeta_fotos, "captura_" + time.strftime("%H%M%S") + ".jpg")
            cv2.imwrite(nombre, frame)
            print("Captura guardada:", nombre)
        elif tecla == ord("v"):
            ver_pasos = not ver_pasos
        elif tecla == ord("r"):
            conteo = {}

    print("\nRESUMEN")
    for nombre, n in sorted(conteo.items()):
        print(" ", nombre, ":", n)
    print("  Fotos tomadas:", i)


if __name__ == "__main__":
    cap = cv2.VideoCapture(CAMARA, cv2.CAP_DSHOW)
    cap.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
    cap.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
    banda = Banda()
    try:
        bucle(cap, banda)
    finally:
        banda.apagar()             # la banda siempre se apaga al salir
        cap.release()
        cv2.destroyAllWindows()
