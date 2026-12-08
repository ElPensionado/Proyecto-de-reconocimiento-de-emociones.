import os, sys, time, queue, threading
from collections import Counter, deque
import cv2
import joblib
import numpy as np
from musica import crear_musica
from caras import EMOCIONES, encontrar_cara, recortar, caracteristicas as hog_cara
import entrenamiento
from bocina import Bocina

PUERTO = "COM5"
TITULO = "Musica segun tu estado de animo"
ESPERA_CAMBIO = 20       # segundos minimos entre cambios de playlist
LECTURAS = 8             # lecturas de la camara que se promedian
MINIMO = 5               # cuantas deben coincidir para decidir
CONFIANZA_CARA = 0.5     # confianza minima para aceptar una emocion
ANCHO_PANEL = 330
CUENTA_ATRAS = 3         # segundos para prepararse antes de cada expresion al registrarse
FOTOS_POR_EXPRESION = 24
INTERVALO_FOTO = 0.25
DECIR_COMANDOS = True     # la bocina repite el comando reconocido
OLVIDAR_PERSONA = 30     # segundos sin ver a nadie para volver a dar la bienvenida

# emocion detectada -> playlist. "neutral" no cambia la musica.
EMOCION_A_PLAYLIST = {"feliz": "feliz", "enojado": "enojado",
                      "triste": "triste", "sorprendido": "sorprendido"}

MODO_MP3 = "mp3" in sys.argv
SIN_VOZ = "sinvoz" in sys.argv
SIN_CAMARA = "sincamara" in sys.argv

cola = queue.Queue()
musica = crear_musica("mp3" if MODO_MP3 else "spotify")
print("Reproductor:", musica.nombre)

est = {"playlist": None, "cambio": 0.0, "pausado": False, "ultimo_cmd": "",
       "modo": "normal",          # normal | nombre | captura | entrenando
       "mensaje": "", "saludo": None}
reg = {}
lock_modelos = threading.Lock()
modelos = {"emociones": None, "personas": None}


def cargar_modelos():
    for clave, archivo in (("emociones", "modelo_caras.joblib"), ("personas", "modelo_personas.joblib")):
        try:
            modelos[clave] = joblib.load(archivo)
        except FileNotFoundError:
            modelos[clave] = None


# ---------- voz ----------
voz = None
if not SIN_VOZ:
    from voz import VozEnVivo
    voz = VozEnVivo(cola, puerto=PUERTO)
    try:
        ambiente, umbral_voz = voz.iniciar()
        print(f"Voz lista. Ruido de fondo: {ambiente:.0f} | se detecta voz sobre: {umbral_voz:.0f}")
    except Exception as e:
        print("No se pudo iniciar la voz:", e)
        voz = None

bocina = Bocina(voz.hablar_pcm) if voz else None
if bocina:
    print("Bocina lista (se dice 'Bienvenido <nombre>' al reconocer a alguien).")


def decir(texto):
    if bocina:
        bocina.decir(texto)

# ---------- camara: emocion y persona ----------
lecturas_emo = deque(maxlen=LECTURAS)
lecturas_per = deque(maxlen=LECTURAS)
compartido = {"frame": None, "region": None}
lock_frame = threading.Lock()
corriendo = True


def estable(lecturas):
    if len(lecturas) < LECTURAS:
        return None
    cuenta = Counter(e for e in lecturas if e)
    if not cuenta:
        return None
    valor, n = cuenta.most_common(1)[0]
    return valor if n >= MINIMO else None


def limpiar_lecturas():
    lecturas_emo.clear()
    lecturas_per.clear()


def hilo_analisis():
    while corriendo:
        with lock_frame:
            frame = compartido["frame"]
        if frame is None or est["modo"] in ("nombre", "captura"):
            time.sleep(0.1)
            continue
        try:
            caja = encontrar_cara(frame)
            if caja is None:
                lecturas_emo.append(None)            # no se ve ninguna cara
                lecturas_per.append(None)
                compartido["region"] = None
            else:
                x = hog_cara(recortar(frame, caja))
                with lock_modelos:
                    em, pe = modelos["emociones"], modelos["personas"]
                p = em["modelo"].predict_proba([x])[0]
                k = int(np.argmax(p))
                lecturas_emo.append(em["clases"][k] if p[k] >= CONFIANZA_CARA else None)
                if pe:
                    q = pe["modelo"].predict_proba([x])[0]
                    j = int(np.argmax(q))
                    lecturas_per.append(pe["clases"][j] if q[j] >= pe["umbral"] else "desconocido")
                compartido["region"] = caja
        except Exception as e:
            print("Error en la camara:", e)
            time.sleep(1)
        time.sleep(0.2)


# ---------- musica y comandos de voz ----------
def ejecutar(clase):
    acciones = {"siguiente": musica.siguiente, "anterior": musica.anterior,
                "pausa": musica.pausa, "play": musica.play}
    acciones[clase]()
    if clase == "pausa":
        est["pausado"] = True
    elif clase == "play":
        est["pausado"] = False
    est["ultimo_cmd"] = clase.upper()
    if DECIR_COMANDOS:
        decir({"siguiente": "Siguiente", "anterior": "Anterior",
               "pausa": "Pausa", "play": "Reproducir"}[clase])
    print(">> comando:", clase.upper())


def paso():
    musica.actualizar()
    while True:
        try:
            clase, conf = cola.get_nowait()
        except queue.Empty:
            break
        ejecutar(clase)
    playlist = EMOCION_A_PLAYLIST.get(estable(lecturas_emo))
    if (est["modo"] == "normal" and playlist and playlist != est["playlist"] and not est["pausado"]
            and time.time() - est["cambio"] >= ESPERA_CAMBIO):
        if musica.reproducir_emocion(playlist):
            est["playlist"] = playlist
            est["cambio"] = time.time()
            print(">> estado de animo:", playlist.upper(), "-> cambia la musica")
        else:
            est["cambio"] = time.time()      # no reintentar de inmediato si fallo
    persona = estable(lecturas_per)
    if persona:
        est["visto"] = time.time()
        if persona != est["saludo"] and est["modo"] == "normal":
            est["saludo"] = persona
            if persona == "desconocido":
                print("Persona desconocida")
                decir("Bienvenido. No te conozco")
            else:
                print("Hola,", persona.capitalize())
                decir("Bienvenido " + persona)
    elif est["saludo"] and time.time() - est.get("visto", 0) > OLVIDAR_PERSONA:
        est["saludo"] = None          # se fue: al volver se le saluda otra vez


# ---------- registro de una persona nueva ----------
def empezar_registro():
    est["modo"] = "nombre"
    reg.clear()
    reg.update({"nombre": "", "i": 0, "inicio": 0.0, "fotos": 0, "ultimo": 0.0, "guardadas": []})
    est["mensaje"] = "Escribe tu nombre y pulsa Enter (Esc cancela)"
    limpiar_lecturas()


def cancelar_registro():
    for ruta in reg.get("guardadas", []):
        try:
            os.remove(ruta)
        except OSError:
            pass
    est["modo"] = "normal"
    est["mensaje"] = "Registro cancelado"
    reg.clear()
    limpiar_lecturas()


def registro_paso(frame):
    if est["modo"] != "captura":
        return
    emocion = EMOCIONES[reg["i"]]
    t = time.time() - reg["inicio"]
    if t < CUENTA_ATRAS:
        est["mensaje"] = f"Pon cara de {emocion.upper()}: empieza en {int(CUENTA_ATRAS - t) + 1}"
        return
    caja = encontrar_cara(frame)
    if caja is None:
        est["mensaje"] = "No se ve tu cara: mirando a la camara"
        return
    est["mensaje"] = f"{emocion.upper()}: {reg['fotos']}/{FOTOS_POR_EXPRESION}  (mueve un poco la cabeza)"
    if time.time() - reg["ultimo"] >= INTERVALO_FOTO:
        reg["guardadas"].append(entrenamiento.guardar_cara(reg["nombre"], emocion, recortar(frame, caja)))
        reg["fotos"] += 1
        reg["ultimo"] = time.time()
    if reg["fotos"] >= FOTOS_POR_EXPRESION:
        reg["i"] += 1
        reg["fotos"] = 0
        reg["inicio"] = time.time()
        if reg["i"] >= len(EMOCIONES):
            empezar_entrenamiento(reg["nombre"])


def empezar_entrenamiento(nombre):
    est["modo"] = "entrenando"
    est["inicio_entrenamiento"] = time.time()
    est["mensaje"] = "Guardando a " + nombre.capitalize() + "..."

    def trabajo():
        try:
            personas = entrenamiento.entrenar_rapido()
            if personas is None:
                est["mensaje"] = "Fotos guardadas. Registra a otra persona para poder reconocerlas."
            else:
                with lock_modelos:
                    modelos["personas"] = personas
                est["mensaje"] = f"Listo. Bienvenido, {nombre.capitalize()}!"
            est["saludo"] = None
        except Exception as e:
            est["mensaje"] = "Error al entrenar: " + str(e)[:60]
            print("Error al entrenar:", e)
        limpiar_lecturas()
        est["modo"] = "normal"

    threading.Thread(target=trabajo, daemon=True).start()


# ---------- pantalla ----------
def escribir(img, texto, x, y, escala=0.6, color=(255, 255, 255), grosor=1):
    cv2.putText(img, texto, (x, y), cv2.FONT_HERSHEY_SIMPLEX, escala, color, grosor, cv2.LINE_AA)


def lineas(texto, ancho=30):
    palabras, actual, salida = texto.split(), "", []
    for p in palabras:
        if len(actual) + len(p) + 1 > ancho and actual:
            salida.append(actual)
            actual = p
        else:
            actual = (actual + " " + p).strip()
    return salida + ([actual] if actual else [])


def dibujar(frame):
    img = frame.copy()
    persona = estable(lecturas_per)
    animo = estable(lecturas_emo)
    region = compartido["region"]
    if region and est["modo"] in ("normal", "entrenando"):
        x, y, w, h = region
        color = (0, 200, 0) if persona and persona != "desconocido" else (0, 140, 255)
        cv2.rectangle(img, (x, y), (x + w, y + h), color, 2)
        if persona:
            escribir(img, persona.capitalize(), x, max(y - 8, 15), 0.7, color, 2)

    panel = np.full((img.shape[0], ANCHO_PANEL, 3), 35, np.uint8)
    escribir(panel, "MUSICA POR ANIMO", 14, 30, 0.7, (255, 255, 0), 2)
    cv2.line(panel, (10, 42), (ANCHO_PANEL - 10, 42), (90, 90, 90), 1)
    y = 78
    if est["modo"] == "nombre":
        escribir(panel, "REGISTRAR PERSONA NUEVA", 14, y, 0.55, (0, 255, 255), 1)
        escribir(panel, "Nombre:", 14, y + 40, 0.6)
        escribir(panel, reg["nombre"] + "_", 14, y + 72, 0.9, (0, 255, 0), 2)
        escribir(panel, "Solo letras y numeros", 14, y + 105, 0.45, (170, 170, 170))
    elif est["modo"] == "captura":
        escribir(panel, "REGISTRANDO A " + reg["nombre"].upper(), 14, y, 0.55, (0, 255, 255), 1)
        escribir(panel, f"Expresion {min(reg['i'] + 1, len(EMOCIONES))} de {len(EMOCIONES)}", 14, y + 34, 0.55)
    else:
        if est["modo"] == "entrenando":
            escribir(panel, f"Entrenando... {int(time.time() - est.get('inicio_entrenamiento', time.time()))} s", 14, y, 0.7, (0, 200, 255), 2)
        elif persona and persona != "desconocido":
            escribir(panel, "Hola,", 14, y, 0.6, (200, 200, 200))
            escribir(panel, persona.capitalize(), 14, y + 38, 1.1, (0, 255, 0), 2)
        elif persona == "desconocido":
            escribir(panel, "No te conozco", 14, y + 10, 0.8, (0, 140, 255), 2)
            escribir(panel, "Pulsa R para registrarte", 14, y + 38, 0.5, (200, 200, 200))
        else:
            escribir(panel, "Buscando una cara...", 14, y + 10, 0.6, (150, 150, 150))
        y += 85
        escribir(panel, "Animo:    " + (animo or "..."), 14, y, 0.6)
        escribir(panel, "Playlist: " + str(est["playlist"] or "-"), 14, y + 30, 0.6)
        escribir(panel, "Musica:   " + musica.nombre, 14, y + 60, 0.6)
        escribir(panel, "Voz:      " + (est["ultimo_cmd"] or "-"), 14, y + 90, 0.6)
    yy = 330
    for linea in lineas(est["mensaje"]):
        escribir(panel, linea, 14, yy, 0.5, (0, 255, 255))
        yy += 22
    cv2.line(panel, (10, panel.shape[0] - 62), (ANCHO_PANEL - 10, panel.shape[0] - 62), (90, 90, 90), 1)
    escribir(panel, "[R] Registrar persona nueva", 14, panel.shape[0] - 38, 0.5, (200, 200, 200))
    escribir(panel, "[Q] Salir", 14, panel.shape[0] - 16, 0.5, (200, 200, 200))
    return np.hstack([img, panel])


def tecla(k):
    """Devuelve False para salir del programa."""
    if est["modo"] == "normal":
        if k == ord("q"):
            return False
        if k in (ord("r"), ord("R")) and modelos["emociones"] is not None:
            empezar_registro()
    elif est["modo"] == "nombre":
        if k == 27:
            cancelar_registro()
        elif k == 13 and len(reg["nombre"]) >= 2:
            est["modo"] = "captura"
            reg["inicio"] = time.time()
        elif k == 8:
            reg["nombre"] = reg["nombre"][:-1]
        elif 32 < k < 127 and len(reg["nombre"]) < 12:
            c = chr(k).lower()
            if c.isalnum():
                reg["nombre"] += c
    elif est["modo"] == "captura":
        if k == 27:
            cancelar_registro()
    elif k == ord("q") and est["modo"] == "entrenando":
        return False
    return True


# ---------- programa ----------
cargar_modelos()
try:
    if SIN_CAMARA:
        print("Modo sin camara. Ctrl+C para salir.")
        while True:
            paso()
            time.sleep(0.05)
    else:
        if modelos["emociones"] is None:
            raise SystemExit("Falta modelo_caras.joblib: ejecuten primero python entrenar_caras.py")
        if modelos["personas"] is None:
            print("Aviso: no hay modelo_personas.joblib, no se reconoceran nombres.")
            print("       Ejecuten: python entrenar_personas.py")
        threading.Thread(target=hilo_analisis, daemon=True).start()
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            raise SystemExit("No se pudo abrir la camara.")
        print("Listo. [R] registrar persona nueva, [Q] salir (en la ventana de la camara).")
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            with lock_frame:
                compartido["frame"] = frame.copy()
            paso()
            registro_paso(frame)
            cv2.imshow(TITULO, dibujar(frame))
            k = cv2.waitKey(1) & 0xFF
            if k != 255 and not tecla(k):
                break
        cap.release()
        cv2.destroyAllWindows()
except KeyboardInterrupt:
    pass
finally:
    corriendo = False
    if bocina:
        bocina.detener()
    if voz:
        voz.detener()
    print("Fin.")
