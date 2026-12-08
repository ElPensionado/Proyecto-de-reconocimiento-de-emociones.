import threading, time
import numpy as np
import serial
import joblib
from caracteristicas import caracteristicas, aplanar
import bocina

MAGIC = b"\xaa\x55\xaa\x55"
RATE = 16000
BYTES_POR_SEG = RATE * 4
COMANDOS = {"siguiente", "anterior", "pausa", "play"}


class VozEnVivo:
    """Escucha el microfono de la placa por UART y pone los comandos en una cola."""

    def __init__(self, cola, puerto="COM5", archivo_modelo="modelo.joblib",
                 umbral_conf=0.6, pausa_entre=1.2, factor_ruido=3, min_umbral=400):
        self.cola = cola
        self.puerto = puerto
        self.umbral_conf = umbral_conf
        self.pausa_entre = pausa_entre
        self.factor_ruido = factor_ruido
        self.min_umbral = min_umbral
        datos = joblib.load(archivo_modelo)
        self.modelo, self.clases = datos["modelo"], datos["clases"]
        self.lock = threading.Lock()
        self.datos = bytearray()
        self.activo = False
        self.ser = None
        self.umbral = None
        self.hablando = False
        self.inicio_habla = 0.0
        self.abortar = False
        self.enviando = False
        self.resincronizar = False

    def _abrir(self):
        ser = serial.Serial()
        ser.port = self.puerto
        ser.baudrate = 921600
        ser.dtr = False
        ser.rts = False
        ser.timeout = 0.1
        ser.open()
        return ser

    def iniciar(self):
        self.ser = self._abrir()
        ser = self.ser
        time.sleep(0.5)
        ser.reset_input_buffer()
        ser.write(b"S")
        buf, t0 = b"", time.time()
        while MAGIC not in buf:
            buf += ser.read(1024)
            if time.time() - t0 > 5:
                ser.close()
                raise RuntimeError("no llego la marca de inicio (revisen el cable UART y el puerto)")
        resto = buf.split(MAGIC, 1)[1]
        self.activo = True
        threading.Thread(target=self._lector, args=(resto,), daemon=True).start()
        time.sleep(1.5)
        ambiente = self._nivel(self._ultimos(1.0))
        self.umbral = max(self.factor_ruido * ambiente, self.min_umbral)
        threading.Thread(target=self._bucle, daemon=True).start()
        return ambiente, self.umbral

    def _lector(self, resto):
        maximo = BYTES_POR_SEG * 3
        ultimo = time.time()          # cuando llego el ultimo dato
        buscando = False              # True = esperando la marca de inicio despues de un reinicio
        ultima_s = 0.0
        while self.activo:
            try:
                chunk = self.ser.read(4096)
            except Exception:
                # el puerto desaparecio (la placa se cayo): intentar abrirlo de nuevo
                try:
                    self.ser.close()
                except Exception:
                    pass
                time.sleep(1.0)
                try:
                    self.ser = self._abrir()
                except Exception:
                    continue
                chunk, buscando, resto, ultimo = b"", True, b"", time.time()
            ahora = time.time()
            if self.hablando:
                # la placa no manda microfono mientras habla; si llegan datos mientras se
                # le esta enviando el audio, es que se reinicio
                if chunk and self.enviando and ahora - self.inicio_habla > 1.0 and not self.abortar:
                    self.abortar = True
                    buscando, resto = True, b""
                    print("   (la placa dejo de responder mientras hablaba)")
                ultimo = ahora
                continue                 # mientras habla NUNCA se escribe nada que no sea el audio
            elif self.resincronizar:
                # despues de hablar se vuelve a alinear el microfono (por si la placa se reinicio)
                self.resincronizar = False
                buscando, resto = True, b""
            elif chunk:
                if not buscando and ahora - ultimo > 1.0:
                    print("   (la placa se reinicio; se vuelve a sincronizar)")
                    buscando, resto = True, b""
                ultimo = ahora
            if buscando:
                resto += chunk
                if MAGIC in resto:
                    resto = resto.split(MAGIC, 1)[1]
                    buscando = False
                    with self.lock:
                        self.datos.clear()
                    chunk = b""
                    print("   (microfono sincronizado de nuevo)")
                else:
                    resto = resto[-8:]
                    if ahora - ultima_s > 0.3:
                        try:
                            self.ser.write(b"S")
                        except Exception:
                            pass
                        ultima_s = ahora
                    continue
            datos = resto + chunk
            usable = len(datos) // 4 * 4
            with self.lock:
                self.datos.extend(datos[:usable])
                if len(self.datos) > maximo:
                    del self.datos[:len(self.datos) - maximo]
            resto = datos[usable:]

    def _ultimos(self, segundos):
        n = int(segundos * BYTES_POR_SEG) // 4 * 4
        with self.lock:
            raw = bytes(self.datos[-n:])
        raw = raw[:len(raw) // 4 * 4]
        return (np.frombuffer(raw, dtype="<i4") >> 16).astype(np.float32)

    @staticmethod
    def _nivel(x):
        if len(x) == 0:
            return 0.0
        x = x - x.mean()
        return float(np.sqrt(np.mean(x ** 2)))

    def _bucle(self):
        while self.activo:
            time.sleep(0.05)
            if self.hablando:
                continue
            x = self._ultimos(0.1)
            if len(x) < 1600 or self._nivel(x) < self.umbral:
                continue
            time.sleep(1.0)                      # esperar a que termine la palabra
            audio = self._ultimos(2.0)
            audio = audio - audio.mean()
            p = self.modelo.predict_proba(aplanar(caracteristicas(audio))[None])[0]
            k = int(np.argmax(p))
            clase, conf = self.clases[k], float(p[k])
            if clase in COMANDOS and conf >= self.umbral_conf:
                self.cola.put((clase, conf))
            else:
                print(f"   (voz ignorada: {clase} {conf:.2f})")
            time.sleep(self.pausa_entre)
            with self.lock:
                self.datos.clear()

    def hablar_pcm(self, pcm):
        """Reproduce audio en la bocina de la placa. Mientras suena, no se escucha el microfono."""
        if not self.ser:
            return
        self.abortar = False
        self.inicio_habla = time.time()
        self.hablando = True
        try:
            self.enviando = True
            try:
                seg = bocina.enviar_pcm(self.ser, pcm, lambda: self.abortar)
            finally:
                self.enviando = False
            if not self.abortar:
                time.sleep(seg * 0.25 + 0.7)     # que termine de sonar y se apague el eco
        finally:
            with self.lock:
                self.datos.clear()
            self.resincronizar = True
            self.hablando = False

    def detener(self):
        self.activo = False
        time.sleep(0.2)
        if self.ser:
            self.ser.close()
