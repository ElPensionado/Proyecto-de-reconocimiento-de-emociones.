import time
from entrenamiento import Datos, entrenar_personas

t0 = time.time()
datos = Datos()
print("Personas registradas:")
for n in datos.nombres:
    print(f"  {n}: {int((datos.personas == n).sum())} fotos")
resultado = entrenar_personas(datos)
print()
for linea in resultado["info"]:
    print(linea)
print(f"\nGuardado: modelo_personas.joblib ({time.time() - t0:.0f} s)")
