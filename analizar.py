import sys, wave
import numpy as np

ruta = sys.argv[1]
with wave.open(ruta) as w:
    rate = w.getframerate()
    x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float64)

print("Duración:", round(len(x) / rate, 2), "s | frecuencia de muestreo:", rate)
print("Offset (media):", int(x.mean()))
x -= x.mean()
print("RMS:", int(np.sqrt(np.mean(x ** 2))), "| pico:", int(np.abs(x).max()))

espectro = np.abs(np.fft.rfft(x * np.hanning(len(x))))
freqs = np.fft.rfftfreq(len(x), 1 / rate)
i = int(np.argmax(espectro))
parte = espectro[i] ** 2 / np.sum(espectro ** 2)
print(f"Frecuencia dominante: {freqs[i]:.0f} Hz ({parte * 100:.0f}% de la energía)")