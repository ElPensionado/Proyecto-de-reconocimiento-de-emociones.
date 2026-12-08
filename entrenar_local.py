import sys
import numpy as np
import joblib
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.calibration import CalibratedClassifierCV
from sklearn.metrics import classification_report, confusion_matrix
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from caracteristicas import cargar_dataset, caracteristicas, aumentar, aplanar

CARPETA = sys.argv[1] if len(sys.argv) > 1 else "dataset"
COPIAS = 4        # variantes aumentadas por cada audio de entrenamiento

rng = np.random.default_rng(42)

clases, audios, y = cargar_dataset(CARPETA)
print("Clases encontradas:", clases)
for i, c in enumerate(clases):
    n = int(np.sum(y == i))
    aviso = "   <-- muy pocas, graben mas" if n < 40 else ""
    print(f"  {c}: {n} audios{aviso}")
if len(clases) < 2:
    raise SystemExit("Se necesitan al menos 2 carpetas con audios en " + CARPETA)

# separar ANTES de aumentar, para que la validacion sea honesta
idx = np.arange(len(audios))
idx_tr, idx_va = train_test_split(idx, test_size=0.2, stratify=y, random_state=42)
ruidos = [audios[i] for i in idx_tr if clases[y[i]] == "ruido"]

X_tr, y_tr = [], []
for i in idx_tr:
    X_tr.append(aplanar(caracteristicas(audios[i])))
    y_tr.append(y[i])
    for _ in range(COPIAS):
        X_tr.append(aplanar(aumentar(audios[i], ruidos, rng)))
        y_tr.append(y[i])
X_tr, y_tr = np.array(X_tr), np.array(y_tr)
X_va = np.array([aplanar(caracteristicas(audios[i])) for i in idx_va])
y_va = y[idx_va]
print("Entrenamiento:", X_tr.shape, "| Validacion:", X_va.shape)

print("Entrenando (puede tardar uno o dos minutos)...")
modelo = make_pipeline(StandardScaler(),
                       CalibratedClassifierCV(SVC(kernel="rbf", C=10, gamma="scale"),
                                              ensemble=False, cv=3))
modelo.fit(X_tr, y_tr)

pred = modelo.predict(X_va)
print()
print(classification_report(y_va, pred, labels=range(len(clases)), target_names=clases, zero_division=0))
cm = confusion_matrix(y_va, pred, labels=range(len(clases)))
print("Matriz de confusion (filas = real, columnas = predicho):")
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
fig.savefig("matriz_confusion.png", dpi=120)

joblib.dump({"modelo": modelo, "clases": clases}, "modelo.joblib")
print("Guardados: modelo.joblib y matriz_confusion.png")
