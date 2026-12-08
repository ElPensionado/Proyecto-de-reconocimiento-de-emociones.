import time
from musica import MusicaSpotify, PLAYLISTS

m = MusicaSpotify()
print("Inicio de sesion correcto.")
print("Dispositivos:", [d["name"] for d in m.dispositivos()])

print("Reproduciendo la playlist de FELIZ...")
print("  ok" if m.reproducir_emocion("feliz") else "  fallo")
time.sleep(8)
print("Siguiente..."); m.siguiente(); time.sleep(5)
print("Anterior..."); m.anterior(); time.sleep(5)
print("Pausa..."); m.pausa(); time.sleep(3)
print("Play..."); m.play(); time.sleep(4)
print("Pausa final."); m.pausa()
print("Listo.")
