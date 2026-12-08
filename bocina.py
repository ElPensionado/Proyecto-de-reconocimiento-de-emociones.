import hashlib, os, queue, subprocess, threading, time, wave

CARPETA = "frases"            # aqui se guardan las frases ya generadas
RATE = 16000
VOLUMEN = 0.8            # volumen del pico mas fuerte (0.0 a 1.0). Es lo que mas corriente pide: si la placa se apaga, bajenlo; si suena muy bajo, subanlo de 0.02 en 0.02
CHUNK = 512
CAB_AUDIO = b"\xa5\x5a\xc3\x3c"      # igual que en el main.py de la placa

_PS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$v = $s.GetInstalledVoices() | Where-Object { $_.VoiceInfo.Culture.Name -like 'es-*' } | Select-Object -First 1
if ($v) { $s.SelectVoice($v.VoiceInfo.Name); Write-Output ('VOZ:' + $v.VoiceInfo.Name) } else { Write-Output 'VOZ:ninguna en espanol' }
$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, [System.Speech.AudioFormat.AudioChannel]::Mono)
$s.SetOutputToWaveFile($env:BOC_SALIDA, $f)
$s.Speak($env:BOC_TEXTO)
$s.Dispose()
"""
_avisada = False


def sintetizar(texto):
    """Devuelve el audio (int16, mono, 16 kHz, en bytes) de la frase. Usa la voz de Windows."""
    global _avisada
    os.makedirs(CARPETA, exist_ok=True)
    nombre = hashlib.md5(texto.lower().encode("utf-8")).hexdigest()[:10] + ".wav"
    ruta = os.path.join(CARPETA, nombre)
    if not os.path.exists(ruta):
        env = dict(os.environ, BOC_TEXTO=texto, BOC_SALIDA=os.path.abspath(ruta))
        r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", _PS],
                           env=env, capture_output=True, text=True, timeout=60)
        if r.returncode != 0 or not os.path.exists(ruta):
            raise RuntimeError("no se pudo generar la voz: " + (r.stderr or r.stdout).strip()[:200])
        if not _avisada and "ninguna" in r.stdout:
            print("Aviso: Windows no tiene voz en espanol instalada; se usa la voz por defecto.")
            _avisada = True
    with wave.open(ruta) as w:
        if (w.getframerate(), w.getnchannels(), w.getsampwidth()) != (RATE, 1, 2):
            raise RuntimeError("el audio generado no es de 16 kHz / mono / 16 bits")
        pcm = w.readframes(w.getnframes())
    import numpy as np
    x = np.frombuffer(pcm, dtype="<i2").astype(np.float32)
    pico = float(np.abs(x).max()) or 1.0
    x = x / pico * 32767 * VOLUMEN              # todas las frases con el mismo pico maximo
    n = min(int(RATE * 0.06), len(x) // 2)      # entrada y salida suaves: evitan el golpe de corriente
    if n > 0:
        rampa = np.linspace(0.0, 1.0, n, dtype=np.float32)
        x[:n] *= rampa
        x[-n:] *= rampa[::-1]
    return np.clip(x, -32768, 32767).astype("<i2").tobytes()


def enviar_pcm(ser, pcm, abortar=None):
    """Manda el audio a la placa al ritmo en que se reproduce (para no desbordar su memoria)."""
    pcm = pcm[:len(pcm) // 2 * 2]
    ser.write(CAB_AUDIO + len(pcm).to_bytes(4, "little"))
    por_seg = RATE * 2
    adelanto = 0.15
    t0 = time.time()
    enviados = 0
    while enviados < len(pcm):
        espera = t0 + enviados / por_seg - adelanto - time.time()
        if espera > 0:
            time.sleep(espera)
        if abortar and abortar():
            break                      # la placa se reinicio: no seguir mandando audio
        trozo = pcm[enviados:enviados + CHUNK]
        ser.write(trozo)
        enviados += len(trozo)
    return enviados / por_seg


class Bocina:
    """Dice frases por la bocina de la placa sin trabar el programa."""

    def __init__(self, enviar):
        self.enviar = enviar                 # funcion(pcm) que manda el audio a la placa
        self.cola = queue.Queue(maxsize=3)
        self.activa = True
        threading.Thread(target=self._trabajo, daemon=True).start()

    def decir(self, texto):
        try:
            self.cola.put_nowait(texto)
        except queue.Full:
            pass

    def _trabajo(self):
        while self.activa:
            try:
                texto = self.cola.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                self.enviar(sintetizar(texto))
            except Exception as e:
                print("Bocina:", e)

    def detener(self):
        self.activa = False
