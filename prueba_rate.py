import serial, time

PUERTO = "COM5"   # cambia por el puerto de tu placa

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

t0 = time.time()
ultimo = t0
total = 0
while time.time() - t0 < 6:
    total += len(ser.read(4096))
    ahora = time.time()
    if ahora - ultimo >= 1:
        print(round(ahora - t0, 1), "s -> bytes recibidos:", total)
        ultimo = ahora

print("Promedio:", int(total / (time.time() - t0)), "bytes/s (esperado: unos 64000)")
ser.close()
