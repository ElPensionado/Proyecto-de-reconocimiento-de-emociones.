import serial, threading, time, wave, os
import numpy as np

PUERTO = "COM5"      # cambia por el puerto de tu placa
RATE = 16000
SEG = 2              # segundos por grabacion
MAGIC = b"\xaa\x55\xaa\x55"

GANANCIA = 2
MIN_PICO = 1500

ser = serial.Serial()
ser.port = PUERTO
ser.baudrate = 921600
ser.dtr = False      # evita que abrir el puerto reinicie la placa
ser.rts = False
ser.timeout = 0.1
ser.open()

time.sleep(0.5)
ser.reset_input_buffer()
ser.write(b"S")

# sincronizar con la marca de inicio
buf = b""
t0 = time.time()
while MAGIC not in buf:
    buf += ser.read(1024)
    if time.time() - t0 > 5:
        raise SystemExit("No llego la marca de inicio. Esta main.py en la placa y Thonny desconectado?")
resto = buf.split(MAGIC, 1)[1]

lock = threading.Lock()
datos = bytearray()
activo = True


def lector(resto):
    global activo
    while activo:
        chunk = resto + ser.read(4096)
        usable = len(chunk) // 4 * 4        # solo muestras completas de 4 bytes
        with lock:
            datos.extend(chunk[:usable])
        resto = chunk[usable:]


threading.Thread(target=lector, args=(resto,), daemon=True).start()


def siguiente_numero(carpeta):
    nums = [int(f.rsplit("_", 1)[1].split(".")[0])
            for f in os.listdir(carpeta) if f.endswith(".wav")]
    return max(nums, default=0) + 1


def medidor(segundos=6):
    t_fin = time.time() + segundos
    while time.time() < t_fin:
        with lock:
            datos.clear()
        time.sleep(0.3)
        with lock:
            raw = bytes(datos)
        n = len(raw) // 4 * 4
        if n:
            m = (np.frombuffer(raw[:n], dtype="<i4") >> 16).astype(np.float64)
            m -= m.mean()
            rms = int(np.sqrt(np.mean(m ** 2)))
            pico = int(np.abs(m).max())
            print("#" * min(rms // 50, 60), "rms", rms, "pico", pico)


palabra = "siguiente"
while True:
    cmd = input(f"[{palabra}] Enter = grabar | m = medidor | otra palabra = cambiar | salir: ").strip()
    if cmd == "salir":
        break
    if cmd == "m":
        print("Habla para ver el nivel (6 s)...")
        medidor()
        continue
    if cmd:
        palabra = cmd
        continue

    for i in ("3", "2", "1"):
        print(i, end=" ", flush=True)
        time.sleep(0.4)
    with lock:
        datos.clear()
    print("HABLA!")
    time.sleep(SEG)
    with lock:
        raw = bytes(datos)
    n = len(raw) // 4 * 4
    if not n:
        print("No llego audio")
        continue

    muestras = (np.frombuffer(raw[:n], dtype="<i4") >> 16).astype(np.float64)
    print("offset:", int(muestras.mean()))      # diagnostico
    muestras -= muestras.mean()                 # quitar offset de continua
    pico = int(np.abs(muestras).max())
    if pico < MIN_PICO and palabra != "ruido":
        print(f"Muy bajo (pico {pico}), no se guardo. Repite mas fuerte o mas cerca.")
        continue
    muestras = np.clip(muestras * GANANCIA, -32768, 32767).astype(np.int16)

    carpeta = f"dataset/{palabra}"
    os.makedirs(carpeta, exist_ok=True)
    ruta = f"{carpeta}/{palabra}_{siguiente_numero(carpeta):03d}.wav"
    with wave.open(ruta, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(muestras.tobytes())
    print("Guardado:", ruta, "| pico:", pico)

activo = False
ser.close()
