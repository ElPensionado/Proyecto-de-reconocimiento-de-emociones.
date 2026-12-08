import os, sys, time
import cv2
from caras import EMOCIONES, encontrar_cara, recortar

if len(sys.argv) < 2:
    raise SystemExit("Uso: python capturar_caras.py TUNOMBRE")
persona = sys.argv[1].lower()

POR_RONDA = 40          # fotos que se toman cada vez que pulsan una tecla
INTERVALO = 0.2         # segundos entre fotos
TECLAS = {ord(str(i + 1)): e for i, e in enumerate(EMOCIONES)}


def siguiente_numero(carpeta):
    nums = [int(f.rsplit("_", 1)[1].split(".")[0]) for f in os.listdir(carpeta)
            if f.startswith(persona + "_") and f.endswith(".png")]
    return max(nums, default=0) + 1


def contar(emocion):
    carpeta = os.path.join("caras", emocion)
    if not os.path.isdir(carpeta):
        return 0
    return sum(1 for f in os.listdir(carpeta) if f.startswith(persona + "_"))


cuenta = {e: contar(e) for e in EMOCIONES}
cap = cv2.VideoCapture(0)
if not cap.isOpened():
    raise SystemExit("No se pudo abrir la camara.")

activa, restantes, ultimo = None, 0, 0.0
print("Teclas:", "  ".join(f"{i + 1} = {e}" for i, e in enumerate(EMOCIONES)), "  |  Q = salir")
print("Pulsen una tecla y hagan esa expresion moviendo un poco la cabeza durante unos 8 segundos.")

while True:
    ok, frame = cap.read()
    if not ok:
        break
    caja = encontrar_cara(frame)
    if activa and caja and time.time() - ultimo >= INTERVALO:
        carpeta = os.path.join("caras", activa)
        os.makedirs(carpeta, exist_ok=True)
        ruta = os.path.join(carpeta, f"{persona}_{siguiente_numero(carpeta):04d}.png")
        cv2.imwrite(ruta, recortar(frame, caja))
        cuenta[activa] += 1
        restantes -= 1
        ultimo = time.time()
        if restantes <= 0:
            print(f"Listo: {activa} ({cuenta[activa]} fotos de {persona})")
            activa = None

    if caja:
        x, y, w, h = caja
        cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 200, 0), 2)
    estado = f"GRABANDO {activa} ({restantes})" if activa else "Pulsen 1-5 para grabar"
    cv2.putText(frame, estado, (10, 28), cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 255), 2)
    if not caja:
        cv2.putText(frame, "No se ve la cara", (10, 58), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
    for i, e in enumerate(EMOCIONES):
        cv2.putText(frame, f"{i + 1} {e}: {cuenta[e]}", (10, frame.shape[0] - 10 - 22 * (len(EMOCIONES) - 1 - i)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
    cv2.imshow("Captura de caras", frame)
    tecla = cv2.waitKey(1) & 0xFF
    if tecla == ord("q"):
        break
    if tecla in TECLAS:
        activa, restantes = TECLAS[tecla], POR_RONDA

cap.release()
cv2.destroyAllWindows()
