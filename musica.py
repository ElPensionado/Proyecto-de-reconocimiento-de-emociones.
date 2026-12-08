import os, random

# Playlists de Spotify (el codigo es la parte final del enlace, sin el "?si=...")
PLAYLISTS = {
    "feliz": "6d0LK1v2796iZl1UmZugyG",
    "enojado": "4zzcYSLcxFogI7QNgH6tjs",
    "triste": "5L65LrkVNtIz40Lhq43Ohv",
    "sorprendido": "1mn1kVUPraJ4RQu5FOVNuU",
}

CARPETA_MP3 = "musica"                      # musica/feliz/, musica/triste/, ...
ARCHIVO_CLAVES = "spotify_claves.txt"       # CLIENT_ID=... y CLIENT_SECRET=...
REDIRECT = "http://127.0.0.1:8888/callback"


def _leer_claves():
    if os.path.exists(ARCHIVO_CLAVES):
        with open(ARCHIVO_CLAVES, encoding="utf-8") as f:
            for linea in f:
                if "=" in linea:
                    k, v = linea.strip().split("=", 1)
                    if k.strip() == "CLIENT_ID":
                        os.environ.setdefault("SPOTIPY_CLIENT_ID", v.strip())
                    elif k.strip() == "CLIENT_SECRET":
                        os.environ.setdefault("SPOTIPY_CLIENT_SECRET", v.strip())
    os.environ.setdefault("SPOTIPY_REDIRECT_URI", REDIRECT)


class MusicaSpotify:
    nombre = "Spotify"

    def __init__(self):
        _leer_claves()
        if not os.environ.get("SPOTIPY_CLIENT_ID") or not os.environ.get("SPOTIPY_CLIENT_SECRET"):
            raise RuntimeError("Faltan las claves de Spotify (archivo " + ARCHIVO_CLAVES + ")")
        import spotipy
        from spotipy.oauth2 import SpotifyOAuth
        self.sp = spotipy.Spotify(auth_manager=SpotifyOAuth(
            scope="user-modify-playback-state user-read-playback-state"))
        self.sp.devices()      # fuerza el inicio de sesion ahora y no a mitad de la demo

    def dispositivos(self):
        return self.sp.devices().get("devices", [])

    def _dispositivo(self):
        lista = self.dispositivos()
        if not lista:
            return None
        for d in lista:
            if d.get("is_active"):
                return d["id"]
        return lista[0]["id"]

    def _llamar(self, accion, *args, **kwargs):
        try:
            accion(*args, **kwargs)
            return True
        except Exception as e:
            print("Spotify:", str(e).splitlines()[0] if str(e) else e)
            return False

    def reproducir_emocion(self, emocion):
        playlist = PLAYLISTS.get(emocion)
        if not playlist:
            return False
        dispositivo = self._dispositivo()
        if dispositivo is None:
            print("Spotify: no hay ningun dispositivo. Abran la app de Spotify en la computadora.")
            return False
        self._llamar(self.sp.shuffle, True, device_id=dispositivo)
        return self._llamar(self.sp.start_playback, device_id=dispositivo,
                            context_uri="spotify:playlist:" + playlist)

    def siguiente(self):
        return self._llamar(self.sp.next_track)

    def anterior(self):
        return self._llamar(self.sp.previous_track)

    def pausa(self):
        return self._llamar(self.sp.pause_playback)

    def play(self):
        return self._llamar(self.sp.start_playback)

    def actualizar(self):
        pass


class MusicaMp3:
    nombre = "MP3 local"

    def __init__(self, carpeta=CARPETA_MP3):
        import pygame
        pygame.mixer.init()
        self.pygame = pygame
        self.carpeta = carpeta
        self.lista = []
        self.i = 0
        self.pausado = False

    def _cargar(self, emocion):
        ruta = os.path.join(self.carpeta, emocion)
        if not os.path.isdir(ruta):
            return []
        archivos = [os.path.join(ruta, f) for f in sorted(os.listdir(ruta))
                    if f.lower().endswith((".mp3", ".wav", ".ogg"))]
        random.shuffle(archivos)
        return archivos

    def _sonar(self):
        self.pygame.mixer.music.load(self.lista[self.i])
        self.pygame.mixer.music.play()
        self.pausado = False
        print("Sonando:", os.path.basename(self.lista[self.i]))

    def reproducir_emocion(self, emocion):
        lista = self._cargar(emocion)
        if not lista:
            print("MP3: no hay canciones en", os.path.join(self.carpeta, emocion))
            return False
        self.lista, self.i = lista, 0
        self._sonar()
        return True

    def siguiente(self):
        if not self.lista:
            return False
        self.i = (self.i + 1) % len(self.lista)
        self._sonar()
        return True

    def anterior(self):
        if not self.lista:
            return False
        self.i = (self.i - 1) % len(self.lista)
        self._sonar()
        return True

    def pausa(self):
        self.pygame.mixer.music.pause()
        self.pausado = True
        return True

    def play(self):
        if self.pausado:
            self.pygame.mixer.music.unpause()
            self.pausado = False
            return True
        if self.lista and not self.pygame.mixer.music.get_busy():
            self._sonar()
        return True

    def actualizar(self):
        # pasa a la siguiente cancion cuando termina la actual
        if self.lista and not self.pausado and not self.pygame.mixer.music.get_busy():
            self.siguiente()


def crear_musica(modo="spotify"):
    if modo == "spotify":
        try:
            return MusicaSpotify()
        except Exception as e:
            print("No se pudo usar Spotify (" + str(e).splitlines()[0] + "). Se usan los MP3 locales.")
    return MusicaMp3()
