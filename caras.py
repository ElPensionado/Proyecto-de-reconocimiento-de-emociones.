import os
import cv2
import numpy as np

EMOCIONES = ["feliz", "enojado", "triste", "sorprendido", "neutral"]
TAM = 64                      # las caras se guardan de 64 x 64 pixeles, en gris
_DETECTOR = None


def detector():
    global _DETECTOR
    if _DETECTOR is None:
        rutas = []
        if os.environ.get("RUTA_CASCADA"):
            rutas.append(os.environ["RUTA_CASCADA"])
        if hasattr(cv2, "data") and hasattr(cv2.data, "haarcascades"):
            rutas.append(os.path.join(cv2.data.haarcascades, "haarcascade_frontalface_default.xml"))
        for ruta in rutas:
            if os.path.exists(ruta):
                det = cv2.CascadeClassifier(ruta)
                if not det.empty():
                    _DETECTOR = det
                    break
        if _DETECTOR is None:
            raise RuntimeError('No se encontro el detector de caras de OpenCV. '
                               'Instalen la version 4: pip install "opencv-python<5"')
    return _DETECTOR


def encontrar_cara(frame):
    """Devuelve (x, y, w, h) de la cara mas grande, o None si no se ve ninguna."""
    gris = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    caras = detector().detectMultiScale(gris, scaleFactor=1.2, minNeighbors=5, minSize=(80, 80))
    if len(caras) == 0:
        return None
    x, y, w, h = max(caras, key=lambda c: c[2] * c[3])
    return int(x), int(y), int(w), int(h)


def recortar(frame, caja):
    x, y, w, h = caja
    gris = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    cara = cv2.resize(gris[y:y + h, x:x + w], (TAM, TAM), interpolation=cv2.INTER_AREA)
    return cv2.equalizeHist(cara)


_HOG = cv2.HOGDescriptor((TAM, TAM), (16, 16), (8, 8), (8, 8), 9)


def caracteristicas(cara):
    """Cara 64x64 en gris -> vector HOG (forma de los bordes: boca, cejas, ojos)."""
    return _HOG.compute(cara).ravel().astype(np.float32)


def variantes(cara, rng, n=2):
    """Copias ligeramente distintas de una cara: espejo, giro, desplazamiento y luz."""
    salida = [cv2.flip(cara, 1)]
    for _ in range(n):
        m = cv2.getRotationMatrix2D((TAM / 2, TAM / 2), rng.uniform(-8, 8), rng.uniform(0.95, 1.08))
        m[:, 2] += rng.uniform(-3, 3, size=2)
        v = cv2.warpAffine(cara, m, (TAM, TAM), borderMode=cv2.BORDER_REPLICATE)
        if rng.random() < 0.5:
            v = cv2.flip(v, 1)
        v = v.astype(np.float32) * rng.uniform(0.85, 1.15) + rng.uniform(-15, 15)
        salida.append(np.clip(v, 0, 255).astype(np.uint8))
    return salida


def crear_modelo(nombre="svm"):
    """Clasificadores que se pueden probar. Todos dan probabilidades (predict_proba)."""
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler
    from sklearn.decomposition import PCA
    from sklearn.svm import SVC, LinearSVC
    from sklearn.linear_model import LogisticRegression
    from sklearn.calibration import CalibratedClassifierCV
    if nombre == "svm":            # SVM con kernel RBF sobre todos los datos HOG
        return make_pipeline(StandardScaler(),
                             CalibratedClassifierCV(SVC(kernel="rbf", C=10, gamma="scale"),
                                                    ensemble=False, cv=3))
    if nombre == "svm_pca":        # el que se uso al principio (comprime a 120 valores)
        return make_pipeline(StandardScaler(), PCA(n_components=120, random_state=0),
                             CalibratedClassifierCV(SVC(kernel="rbf", C=10, gamma="scale"),
                                                    ensemble=False, cv=3))
    if nombre == "lineal":
        return make_pipeline(StandardScaler(),
                             CalibratedClassifierCV(LinearSVC(C=0.01, max_iter=5000),
                                                    ensemble=False, cv=3))
    if nombre == "logistica":
        return make_pipeline(StandardScaler(), LogisticRegression(C=0.05, max_iter=500))
    raise ValueError("modelo desconocido: " + nombre)


MODELOS = ["svm", "svm_pca", "lineal", "logistica"]


def ultima_ronda(personas, y, numeros, por_ronda=40):
    """Marca (True) las fotos de la ultima ronda de cada persona y expresion."""
    ronda = (numeros - 1) // por_ronda
    marca = np.zeros(len(y), dtype=bool)
    for p in sorted(set(personas)):
        for i in sorted(set(y)):
            g = np.where((personas == p) & (y == i))[0]
            if len(g) and ronda[g].max() > 0:
                marca[g[ronda[g] == ronda[g].max()]] = True
    return marca
