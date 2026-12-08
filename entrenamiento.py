import os, joblib
import numpy as np
import cv2
from sklearn.model_selection import train_test_split
from caras import EMOCIONES, caracteristicas, variantes, crear_modelo, ultima_ronda

CARPETA = "caras"


def guardar_cara(persona, emocion, cara, carpeta=CARPETA):
    """Guarda una cara 64x64 como caras/<emocion>/<persona>_NNNN.png y devuelve la ruta."""
    destino = os.path.join(carpeta, emocion)
    os.makedirs(destino, exist_ok=True)
    nums = [int(f.rsplit("_", 1)[1].split(".")[0]) for f in os.listdir(destino)
            if f.startswith(persona + "_") and f.endswith(".png")]
    ruta = os.path.join(destino, f"{persona}_{max(nums, default=0) + 1:04d}.png")
    cv2.imwrite(ruta, cara)
    return ruta


class Datos:
    """Carga todas las fotos de caras/ y calcula sus caracteristicas una sola vez."""

    def __init__(self, carpeta=CARPETA, aumentos=2, semilla=42):
        self.clases_emo = [e for e in EMOCIONES if os.path.isdir(os.path.join(carpeta, e))]
        caras, emo, personas, numeros = [], [], [], []
        for i, e in enumerate(self.clases_emo):
            for f in sorted(os.listdir(os.path.join(carpeta, e))):
                if f.lower().endswith(".png"):
                    img = cv2.imread(os.path.join(carpeta, e, f), cv2.IMREAD_GRAYSCALE)
                    if img is not None:
                        caras.append(img)
                        emo.append(i)
                        personas.append(f.split("_")[0])
                        numeros.append(int(f.rsplit("_", 1)[1].split(".")[0]))
        if not caras:
            raise RuntimeError("No hay fotos en la carpeta " + carpeta)
        self.caras = caras
        self.emo = np.array(emo)
        self.personas = np.array(personas)
        self.numeros = np.array(numeros)
        self.nombres = sorted(set(self.personas.tolist()))
        self.pers = np.array([self.nombres.index(p) for p in self.personas])
        rng = np.random.default_rng(semilla)
        self.X = np.array([caracteristicas(c) for c in caras])
        aug, dueno = [], []
        for k, c in enumerate(caras):
            for v in variantes(c, rng, aumentos):
                aug.append(caracteristicas(v))
                dueno.append(k)
        self.Xa, self.dueno = np.array(aug), np.array(dueno)

    def entrenamiento(self, indices, etiquetas):
        marca = np.zeros(len(self.caras), dtype=bool)
        marca[indices] = True
        sel = marca[self.dueno]
        X = np.vstack([self.X[indices], self.Xa[sel]])
        y = np.concatenate([etiquetas[indices], etiquetas[self.dueno[sel]]])
        return X, y


def entrenar_emociones(datos, modelo="svm", archivo="modelo_caras.joblib"):
    X, y = datos.entrenamiento(np.arange(len(datos.caras)), datos.emo)
    m = crear_modelo(modelo)
    m.fit(X, y)
    resultado = {"modelo": m, "clases": datos.clases_emo}
    joblib.dump(resultado, archivo)
    return resultado


def _umbral(datos, info):
    """Elige la confianza minima para decir 'es Pablo' y no 'Desconocido'."""
    todos = np.arange(len(datos.caras))
    ultima = ultima_ronda(datos.personas, datos.emo, datos.numeros)
    if ultima.any() and (~ultima).any():
        tr, va = todos[~ultima], todos[ultima]
    else:
        tr, va = train_test_split(todos, test_size=0.25, stratify=datos.pers, random_state=0)
    X, y = datos.entrenamiento(tr, datos.pers)
    m = crear_modelo("logistica").fit(X, y)
    p = m.predict_proba(datos.X[va])
    conocidos = p.max(axis=1)
    acierto = float(np.mean(m.classes_[p.argmax(axis=1)] == datos.pers[va]))
    info.append(f"Reconoce a las personas registradas en una toma nueva: {acierto * 100:.0f}%")

    desconocidos = []
    if len(datos.nombres) >= 3:
        for p_idx in range(len(datos.nombres)):
            tr2 = todos[datos.pers != p_idx]
            va2 = todos[datos.pers == p_idx]
            X2, y2 = datos.entrenamiento(tr2, datos.pers)
            m2 = crear_modelo("logistica").fit(X2, y2)
            desconocidos.extend(m2.predict_proba(datos.X[va2]).max(axis=1))
    if desconocidos:
        desconocidos = np.array(desconocidos)
        mejor, umbral = -1.0, 0.8
        for t in np.linspace(0.5, 0.95, 46):
            tpr, tnr = float(np.mean(conocidos >= t)), float(np.mean(desconocidos < t))
            if 0.5 * (tpr + tnr) > mejor:
                mejor, umbral = 0.5 * (tpr + tnr), float(t)
        info.append(f"Umbral para 'Desconocido': {umbral:.2f} (reconoce a un extrano como tal "
                    f"{float(np.mean(desconocidos < umbral)) * 100:.0f}% de las veces; "
                    f"acepta a un registrado {float(np.mean(conocidos >= umbral)) * 100:.0f}%)")
    else:
        umbral = float(np.clip(np.percentile(conocidos, 5), 0.6, 0.9))
        info.append(f"Umbral para 'Desconocido': {umbral:.2f} (estimado; con solo 2 personas no se puede "
                    "medir. Registren a 1 o 2 companeros mas y se calibra solo).")
    return umbral


def entrenar_personas(datos, archivo="modelo_personas.joblib"):
    if len(datos.nombres) < 2:
        raise RuntimeError("Hacen falta fotos de al menos 2 personas para reconocerlas.")
    info = []
    umbral = _umbral(datos, info)
    X, y = datos.entrenamiento(np.arange(len(datos.caras)), datos.pers)
    m = crear_modelo("logistica").fit(X, y)
    resultado = {"modelo": m, "clases": datos.nombres, "umbral": umbral, "info": info}
    joblib.dump(resultado, archivo)
    return resultado


def entrenar_todo():
    datos = Datos()
    return entrenar_emociones(datos), (entrenar_personas(datos) if len(datos.nombres) >= 2 else None)


def entrenar_rapido():
    """Para cuando se registra a alguien: solo se re-aprende a reconocer a las personas
    (segundos). El modelo de emociones no cambia; se actualiza con entrenar_caras.py."""
    datos = Datos(aumentos=1)
    if len(datos.nombres) < 2:
        return None
    return entrenar_personas(datos)
