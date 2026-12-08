import sys, threading, time
import serial
from bocina import sintetizar, enviar_pcm

PUERTO = "COM5"
texto = " ".join(sys.argv[1:]) or "Bienvenido Luis"

ser = serial.Serial()
ser.port = PUERTO
ser.baudrate = 921600
ser.dtr = False
ser.rts = False
ser.timeout = 0.1
ser.open()
time.sleep(0.5)
ser.reset_input_buffer()

def vaciar():                      # descarta el audio del microfono que sigue llegando
    while ser.is_open:
        try:
            ser.read(4096)
        except Exception:
            break


threading.Thread(target=vaciar, daemon=True).start()

print("Generando la voz:", texto)
pcm = sintetizar(texto)
print("Enviando a la bocina...")
seg = enviar_pcm(ser, pcm)
time.sleep(seg * 0.2 + 0.5)
print("Listo. Duracion:", round(seg, 1), "s")
ser.close()
