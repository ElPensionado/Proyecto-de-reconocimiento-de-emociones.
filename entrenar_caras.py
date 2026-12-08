import os, sys, joblib
import numpy as np
import cv2
from sklearn.model_selection import train_test_split
from sklearn.metrics import classification_report, confusion_matrix
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from caras import EMOCIONES, caracteristicas, variantes, crear_modelo, ultima_ronda

CARPETA = "caras"
MODELO = sys.argv[1] if len(sys.argv) > 1 else "svm"   # svm, svm_pca, lineal, logistica
rng = np.random.default_rng(42)

# ---------- cargar ----------
clases = [e for e in EMOCIONES if os.path.isdir(os.path.join(CARPETA, e))]
caras, y, personas, numeros = [], [], [], []
for i, e in enumerate(clases):
    for f in sorted(os.listdir(os.path.join(CARPETA, e))):
        if f.lower().endswith(".png"):
            img = cv2.imread(os.path.join(CARPETA, e, f), cv2.IMREAD_GRAYSCALE)
            if img is not None:
                caras.append(img)
                y.append(i)
                personas.append(f.split("_")[0])
                numeros.append(int(f.rsplit("_", 1)[1].split(".")[0]))
y, personas, numeros = np.array(y), np.array(personas), np.array(numeros)
print("Modelo:", MODELO)
print("Emociones:", clases)
for i, e in enumerate(clases):
    n = int(np.sum(y == i))
    print(f"  {e}: {n} fotos" + ("   <-- muy pocas" if n < 100 else ""))
lista_personas = sorted(set(personas))
print("Personas:", ", ".join(f"{p} ({int(np.sum(personas == p))})" for p in lista_personas))
if len(clases) < 2:
    raise SystemExit("Se necesitan al menos 2 emociones en la carpeta " + CARPETA)


# ---------- entrenar ----------
def matriz(indices):
    X, yy = [], []
    for k in indices:
        X.append(caracteristicas(caras[k]))
        yy.append(y[k])
        for v in variantes(caras[k], rng):
            X.append(caracteristicas(v))
            yy.append(y[k])
    return np.array(X), np.array(yy)


def nuevo_modelo():
    return crear_modelo(MODELO)


todos = np.arange(len(caras))
POR_RONDA = 40          # cada pulsacion de capturar_caras.py toma 40 fotos


def evaluar(idx_tr, idx_va):
    m = nuevo_modelo()
    Xtr, ytr = matriz(idx_tr)
    m.fit(Xtr, ytr)
    pred = m.predict(np.array([caracteristicas(caras[k]) for k in idx_va]))
    return y[idx_va], pred


# --- Prueba A: las mismas personas, una toma nueva (la ultima ronda de cada expresion) ---
ultima = ultima_ronda(personas, y, numeros, POR_RONDA)
if ultima.any() and (~ultima).any():
    print("\nPRUEBA A - las mismas personas en una toma nueva (como sera en la demostracion):")
    reales, predichas = evaluar(todos[~ultima], todos[ultima])
    print(f"  aciertos: {np.mean(reales == predichas) * 100:.0f}%")
else:
    print("\nAVISO: hay una sola ronda por expresion; repitan cada tecla 3 veces para poder evaluar.")
    tr, va = train_test_split(todos, test_size=0.25, stratify=y, random_state=42)
    reales, predichas = evaluar(tr, va)
    print(f"  aciertos (optimista): {np.mean(reales == predichas) * 100:.0f}%")

# --- Prueba B: una persona que el modelo nunca vio ---
if len(lista_personas) >= 2:
    print("\nPRUEBA B - una persona que el modelo nunca vio (entrena con las demas):")
    accs = []
    for p in lista_personas:
        r, pr = evaluar(todos[personas != p], todos[personas == p])
        accs.append(float(np.mean(r == pr)))
        print(f"  probando con {p}: {accs[-1] * 100:.0f}%")
    if len(lista_personas) < 4:
        print("  (con pocas personas esta prueba sale baja: el modelo solo aprendio de una o dos caras.")
        print("   Mejora mucho al sumar mas companeros.)")

print()
print(classification_report(reales, predichas, labels=range(len(clases)), target_names=clases, zero_division=0))
cm = confusion_matrix(reales, predichas, labels=range(len(clases)))
print("Matriz de confusion de la PRUEBA A (filas = real, columnas = predicho):")
print(cm)

fig, ax = plt.subplots(figsize=(6, 5))
ax.imshow(cm, cmap="Blues")
ax.set_xticks(range(len(clases)))
ax.set_yticks(range(len(clases)))
ax.set_xticklabels(clases, rotation=45, ha="right")
ax.set_yticklabels(clases)
ax.set_xlabel("Predicho")
ax.set_ylabel("Real")
for i in range(len(clases)):
    for j in range(len(clases)):
        ax.text(j, i, int(cm[i, j]), ha="center", va="center")
fig.tight_layout()
fig.savefig("matriz_confusion_caras.png", dpi=120)

print("\nEntrenando el modelo final con todas las fotos...")
final = nuevo_modelo()
Xall, yall = matriz(todos)
final.fit(Xall, yall)
joblib.dump({"modelo": final, "clases": clases}, "modelo_caras.joblib")
print("Guardados: modelo_caras.joblib y matriz_confusion_caras.png")
