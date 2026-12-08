import os, wave
import numpy as np

RATE = 16000
VENTANA = 16000      # 1 segundo de audio
N_FFT = 512
HOP = 160            # 10 ms
N_MEL = 40


def leer_wav(ruta):
    with wave.open(ruta) as w:
        return np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32)


def recortar_1s(x, desplazar=0):
    """Toma 1 s de audio centrado en el punto de mayor energia (donde esta la palabra)."""
    if len(x) < VENTANA:
        x = np.pad(x, (0, VENTANA - len(x)))
    energia = np.convolve(x ** 2, np.ones(1600, dtype=np.float32) / 1600, mode="same")
    centro = int(np.argmax(energia)) + int(desplazar)
    ini = min(max(centro - VENTANA // 2, 0), len(x) - VENTANA)
    return x[ini:ini + VENTANA]


def _mel(f):
    return 2595 * np.log10(1 + f / 700)


def _imel(m):
    return 700 * (10 ** (m / 2595) - 1)


def _banco_mel():
    puntos = _imel(np.linspace(_mel(50), _mel(RATE / 2), N_MEL + 2))
    bins = np.floor((N_FFT + 1) * puntos / RATE).astype(int)
    banco = np.zeros((N_MEL, N_FFT // 2 + 1), dtype=np.float32)
    for i in range(1, N_MEL + 1):
        izq, centro, der = bins[i - 1], bins[i], bins[i + 1]
        for k in range(izq, centro):
            banco[i - 1, k] = (k - izq) / max(centro - izq, 1)
        for k in range(centro, der):
            banco[i - 1, k] = (der - k) / max(der - centro, 1)
    return banco


BANCO = _banco_mel()


def caracteristicas(x, desplazar=0):
    """Audio -> espectrograma log-mel normalizado, forma (97, 40, 1)."""
    x = recortar_1s(x.astype(np.float32), desplazar)
    x = x - x.mean()
    x = x / (np.abs(x).max() + 1e-6)
    ventana = np.hanning(N_FFT).astype(np.float32)
    n = 1 + (len(x) - N_FFT) // HOP
    idx = np.arange(N_FFT)[None, :] + HOP * np.arange(n)[:, None]
    espectro = np.abs(np.fft.rfft(x[idx] * ventana, axis=1)) ** 2
    log_mel = np.log(espectro @ BANCO.T + 1e-6)
    log_mel = (log_mel - log_mel.mean()) / (log_mel.std() + 1e-6)
    return log_mel.astype(np.float32)[..., None]


def aumentar(x, ruidos, rng):
    """Variante aleatoria de un audio: desplazamiento, ruido blanco y ruido real."""
    x = x.astype(np.float32).copy()
    desplazar = int(rng.integers(-4000, 4001))
    rms = float(np.sqrt(np.mean(x ** 2))) + 1e-6
    x = x + rng.standard_normal(len(x)).astype(np.float32) * rms * rng.uniform(0.0, 0.15)
    if ruidos:
        r = ruidos[int(rng.integers(len(ruidos)))]
        if len(r) < len(x):
            r = np.pad(r, (0, len(x) - len(r)))
        ini = int(rng.integers(0, len(r) - len(x) + 1))
        r = r[ini:ini + len(x)]
        x = x + r * rms / (float(np.sqrt(np.mean(r ** 2))) + 1e-6) * rng.uniform(0.0, 0.3)
    return caracteristicas(x, desplazar)


def cargar_dataset(carpeta="dataset"):
    clases = sorted(d for d in os.listdir(carpeta)
                    if os.path.isdir(os.path.join(carpeta, d)) and not d.startswith((".", "_")))
    audios, etiquetas = [], []
    for i, c in enumerate(clases):
        for f in sorted(os.listdir(os.path.join(carpeta, c))):
            if f.lower().endswith(".wav"):
                audios.append(leer_wav(os.path.join(carpeta, c, f)))
                etiquetas.append(i)
    return clases, audios, np.array(etiquetas)


def aplanar(f):
    """(97, 40, 1) -> vector de 960 valores (promedia el tiempo de 4 en 4 tramos)."""
    f = f[:96, :, 0]
    return f.reshape(24, 4, N_MEL).mean(axis=1).reshape(-1)
