import sys, threading, time
import numpy as np
import serial
import joblib
from caracteristicas import caracteristicas, aplanar

PUERTO = "COM5"                 # puerto UART de la placa
MAGIC = b"\xaa\x55\xaa\x55"
RATE = 16000
BYTES_POR_SEG = RATE * 4

UMBRAL_CONF = 0.6               # confianza minima para ejecutar un comando
PAUSA_ENTRE = 1.2               # segundos de descanso despues de cada comando
FACTOR_RUIDO = 3                # la voz debe superar 3 veces el ruido de fondo
MIN_UMBRAL = 400                # nivel minimo para considerar que alguien habla

# clase del modelo -> teclas que se pulsan (varias a la vez = combinacion)
# Ctrl+Derecha / Ctrl+Izquierda funcionan con la ventana del reproductor al frente.
# Para usar las teclas multimedia (funcionan sin ventana al frente), cambien por:
#   "siguiente": ("nexttrack",), "anterior": ("prevtrack",)
ACCIONES = {"siguiente": ("ctrl", "right"), "anterior": ("ctrl", "left"),
            "pausa": ("playpause",), "play": ("playpause",)}

SOLO_MOSTRAR = "prueba" in sys.argv      # python en_vivo.py prueba  -> no pulsa teclas
pyautogui = None
if not SOLO_MOSTRAR:
    try:
        import pyautogui
    except ImportError:
        print("Falta pyautogui (pip install pyautogui): se ejecuta en modo prueba.")
        SOLO_MOSTRAR = True

datos_modelo = joblib.load("modelo.joblib")
modelo = datos_modelo["modelo"]
clases = datos_modelo["clases"]

ser = serial.Serial()
ser.port = PUERTO
ser.baudrate = 921600
ser.dtr = False
ser.rts = False
ser.timeout = 0.1
ser.open()

time.sleep(0.5)
ser.reset_input_buffer()
ser.write(b"S")

buf = b""
t0 = time.time()
while MAGIC not in buf:
    buf += ser.read(1024)
    if time.time() - t0 > 5:
        raise SystemExit("No llego la marca de inicio. Revisen el cable del puerto UART y el PUERTO.")
resto = buf.split(MAGIC, 1)[1]

lock = threading.Lock()
datos = bytearray()
MAXIMO = BYTES_POR_SEG * 3       # guardar solo los ultimos 3 segundos
activo = True


def lector(resto):
    while activo:
        chunk = resto + ser.read(4096)
        usable = len(chunk) // 4 * 4
        with lock:
            datos.extend(chunk[:usable])
            if len(datos) > MAXIMO:
                del datos[:len(datos) - MAXIMO]
        resto = chunk[usable:]


threading.Thread(target=lector, args=(resto,), daemon=True).start()


def ultimos(segundos):
    n = int(segundos * BYTES_POR_SEG) // 4 * 4
    with lock:
        raw = bytes(datos[-n:])
    raw = raw[:len(raw) // 4 * 4]
    return (np.frombuffer(raw, dtype="<i4") >> 16).astype(np.float32)


def nivel(x):
    x = x - x.mean()
    return float(np.sqrt(np.mean(x ** 2)))


print("Midiendo el ruido de fondo, no hablen...")
time.sleep(1.5)
ambiente = nivel(ultimos(1.0))
umbral = max(FACTOR_RUIDO * ambiente, MIN_UMBRAL)
print(f"Ruido de fondo: {ambiente:.0f} | se detecta voz sobre: {umbral:.0f}")
print("Listo. Digan un comando (Ctrl+C para salir).")
if SOLO_MOSTRAR:
    print("MODO PRUEBA: solo se muestra lo que se entiende, no se pulsan teclas.")

try:
    while True:
        time.sleep(0.05)
        x = ultimos(0.1)
        if len(x) < 1600 or nivel(x) < umbral:
            continue
        time.sleep(1.0)                      # esperar a que termine la palabra
        audio = ultimos(2.0)
        audio = audio - audio.mean()
        p = modelo.predict_proba(aplanar(caracteristicas(audio))[None])[0]
        k = int(np.argmax(p))
        clase, conf = clases[k], float(p[k])
        detalle = " ".join(f"{c}:{q:.2f}" for c, q in zip(clases, p))
        if clase in ACCIONES and conf >= UMBRAL_CONF:
            print(f">> {clase.upper()} ({conf:.2f})   [{detalle}]")
            if not SOLO_MOSTRAR:
                pyautogui.hotkey(*ACCIONES[clase])
        else:
            print(f"   ignorado: {clase} ({conf:.2f})   [{detalle}]")
        time.sleep(PAUSA_ENTRE)
        with lock:
            datos.clear()
except KeyboardInterrupt:
    pass
finally:
    activo = False
    ser.close()
