from machine import I2S, Pin, UART
import machine, sys, time

# Anota por que arranco la placa (1 = se quedo sin energia, 3 = se trabo, 5 = reinicio por programa)
try:
    with open("arranque.txt", "a") as f:
        f.write(str(machine.reset_cause()) + "\n")
except Exception:
    pass

MAGIC = b"\xaa\x55\xaa\x55"          # respuesta a la sincronizacion
CAB_AUDIO = b"\xa5\x5a\xc3\x3c"      # inicio de un audio para la bocina (4 bytes poco comunes)
MAX_AUDIO = 16000 * 2 * 8             # 8 segundos como maximo

# Microfono INMP441 (entrada)
mic = I2S(0, sck=Pin(4), ws=Pin(5), sd=Pin(6),
          mode=I2S.RX, bits=32, format=I2S.MONO,
          rate=16000, ibuf=16000)

# Amplificador MAX98357A (salida): BCLK=GPIO15, LRC=GPIO16, DIN=GPIO7
spk = I2S(1, sck=Pin(15), ws=Pin(16), sd=Pin(7),
          mode=I2S.TX, bits=16, format=I2S.MONO,
          rate=16000, ibuf=8192)

# UART1 en los pines GPIO43 (TX) y GPIO44 (RX), los del puerto UART/COM de la placa
uart = UART(1, baudrate=921600, tx=Pin(43), rx=Pin(44),
            txbuf=8192, rxbuf=8192, timeout=100)

buf = bytearray(2048)
mv = memoryview(buf)
audio = bytearray(1024)
av = memoryview(audio)


def leer_exacto(n):
    datos = b""
    t0 = time.ticks_ms()
    while len(datos) < n:
        d = uart.read(n - len(datos))
        if d:
            datos += d
        elif time.ticks_diff(time.ticks_ms(), t0) > 1000:
            return None
    return datos


def reproducir():
    """La PC manda CAB_AUDIO + largo (4 bytes) + audio 16 bits mono 16 kHz."""
    cab = leer_exacto(4)
    if cab is None:
        return
    falta = int.from_bytes(cab, "little")
    if falta <= 0 or falta > MAX_AUDIO or falta % 2:
        return                      # largo absurdo: eran bytes sueltos, no un audio
    resto = 0                       # byte suelto si llego un numero impar de bytes
    t0 = time.ticks_ms()
    while falta > 0:
        k = uart.readinto(av[resto:], min(len(audio) - resto, falta))
        if k:
            falta -= k
            total = resto + k
            usable = total - (total % 2)
            if usable:
                spk.write(av[:usable])
            if total % 2:
                audio[0] = audio[usable]
                resto = 1
            else:
                resto = 0
            t0 = time.ticks_ms()
        elif time.ticks_diff(time.ticks_ms(), t0) > 1000:
            break
    spk.write(bytes(2048))          # un poco de silencio para evitar el "clic" final


def principal():
    while True:
        n = mic.readinto(buf)
        uart.write(mv[:n])
        if uart.any():
            c = uart.read(1)
            if c == b"S":               # la PC pide sincronizar
                uart.write(MAGIC)
            elif c == CAB_AUDIO[:1]:    # puede ser el inicio de un audio: se verifica
                resto = leer_exacto(3)
                if resto is not None and resto == CAB_AUDIO[1:]:
                    reproducir()


try:
    principal()
except Exception as e:                  # si algo falla: se anota el error y se reinicia sola
    try:
        with open("error.txt", "w") as f:
            sys.print_exception(e, f)
    except Exception:
        pass
    time.sleep_ms(200)
    machine.reset()
