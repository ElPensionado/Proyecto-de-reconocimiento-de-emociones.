# Música según el estado de ánimo con ESP32-S3

Proyecto de Ingeniería en Sistemas Computacionales. La cámara de la PC reconoce el rostro y la expresión de la persona, el sistema pone música acorde a su ánimo y se controla por voz con un ESP32-S3 que funciona como micrófono y bocina.

## Qué hace

- Reconoce la expresión de la cara: feliz, enojado, triste, sorprendido o neutral.
- Reconoce a la persona por su rostro y la saluda por la bocina del ESP32: «Bienvenido <nombre>». Si no la conoce, muestra «Desconocido».
- Cambia de playlist según el ánimo (Spotify Premium; MP3 locales como respaldo).
- Obedece cuatro comandos de voz: **siguiente**, **anterior**, **pausa** y **play**.
- Permite registrar personas nuevas desde el menú de la ventana (tecla **R**).

Restricciones del proyecto: la placa se programa con Thonny en MicroPython, no hay WiFi (todo va por cable USB) y los modelos de reconocimiento se entrenaron con datos propios del equipo.

## Arquitectura

La PC hace todo el reconocimiento y toma las decisiones; el ESP32-S3 solo captura el audio del micrófono y reproduce el audio que la PC le manda.

```
 ESP32-S3 (main.py)                        PC (principal.py)
┌────────────────────┐                  ┌──────────────────────────────┐
│ Micrófono INMP441  │                  │ voz.py        caras.py       │
│        │           │  audio micrófono │ (comandos)    (emoción y     │
│        ▼           │ ───────────────▶ │     │          persona)      │
│ main.py            │   cable UART     │     └────┬───────┘           │
│        ▲           │      (COM5)      │          ▼                   │
│        │           │ ◀─────────────── │     principal.py             │
│ Amplificador       │   audio de voz   │     │            │           │
│ MAX98357A + bocina │                  │ bocina.py     musica.py      │
└────────────────────┘                  └──────────────────────────────┘
```

## Materiales

**Hardware**

| Componente | Para qué sirve |
| --- | --- |
| ESP32-S3-N16R8 (dos puertos USB-C) | Captura y reproduce audio. Un puerto es el USB nativo (COM3, para Thonny) y el otro el UART (COM5, datos con la PC) |
| Micrófono INMP441 | Entrada de audio digital (I2S) |
| Amplificador MAX98357A + bocina | Salida de audio (I2S) |
| Dos cables USB-C de datos | Uno a COM3 y otro a COM5 |
| Cargador de celular de 5 V | Alimenta la placa por COM3 |
| Fuente de 5 V externa para el amplificador | Con el GND unido al de la placa |
| Protoboard, cables y botón de reset externo | Conexiones y reinicio rápido |
| Laptop con Windows y cámara web | Corre todo el reconocimiento |

**Software**

| Programa o librería | Para qué sirve |
| --- | --- |
| Thonny y MicroPython 1.29.0 (`ESP32_GENERIC_S3-SPIRAM_OCT`) | Programar la placa |
| Python 3.13 | Programas de la PC |
| numpy, scikit-learn, joblib | Características de audio, modelos y guardado de modelos |
| opencv-python **menor que 5** | Cámara, detector de caras y descriptor HOG |
| pyserial | Comunicación con la placa |
| spotipy | Control de Spotify |
| pygame | MP3 locales (respaldo) |
| Spotify Premium con la app abierta en la PC | Música principal |

## Conexiones

| Dispositivo | Pin del dispositivo | Pin de la placa o conexión |
| --- | --- | --- |
| Micrófono INMP441 | SCK | GPIO4 |
| Micrófono INMP441 | WS | GPIO5 |
| Micrófono INMP441 | SD | GPIO6 |
| Micrófono INMP441 | VDD | 3V3 |
| Micrófono INMP441 | GND | GND |
| Amplificador MAX98357A | BCLK | GPIO15 |
| Amplificador MAX98357A | LRC | GPIO16 |
| Amplificador MAX98357A | DIN | GPIO7 |
| Amplificador MAX98357A | VIN | 5 V de la fuente externa |
| Amplificador MAX98357A | GND | GND común con la placa |
| Amplificador MAX98357A | SD | Unido a VIN |
| Amplificador MAX98357A | GAIN | GND (12 dB) |
| Botón de reset externo | Dos patas | Pin RST y GND |

La comunicación con la PC no lleva cables propios: GPIO43 y GPIO44 ya van al puerto UART de la placa.

Reglas importantes:

- **No** alimentar el amplificador desde el pin 3V3: la placa se queda sin energía cuando suena la bocina.
- El GND del amplificador y el de la placa deben estar unidos.
- No conectar nada a GPIO43, GPIO44 (UART) ni a GPIO19, GPIO20 (USB). Los pines 35, 36 y 37 los usa la PSRAM y los 0, 3, 45 y 46 son de arranque.

## Estructura de archivos

| Archivo | Dónde | Qué hace |
| --- | --- | --- |
| `main.py` | ESP32 | Manda el audio del micrófono a la PC y reproduce el audio que la PC le envía |
| `principal.py` | PC | Programa principal: cámara, menú, voz, música y bocina |
| `voz.py` | PC | Escucha el micrófono de la placa y reconoce los comandos |
| `bocina.py` | PC | Genera la voz con Windows y la manda a la bocina |
| `musica.py` | PC | Spotify y reproductor de MP3 locales |
| `caras.py` | PC | Detector de caras, descriptor HOG y clasificadores |
| `entrenamiento.py` | PC | Carga las fotos y entrena los modelos de emociones y de personas |
| `entrenar_caras.py` | PC | Entrena y evalúa el modelo de emociones |
| `entrenar_personas.py` | PC | Entrena el modelo que reconoce los nombres |
| `capturar_caras.py` | PC | Toma las fotos de caras |
| `diagnostico_caras.py` | PC | Hoja de contactos de fotos y comparación de clasificadores |
| `receptor.py` | PC | Graba los audios de cada comando |
| `caracteristicas.py` | PC | Características del audio (log-mel) |
| `entrenar_local.py` | PC | Entrena el modelo de voz |
| `probar_spotify.py`, `probar_bocina.py` | PC | Pruebas sueltas |
| `analizar.py`, `prueba_rate.py` | PC | Diagnóstico de audio y de velocidad del cable |
| `spotify_claves.txt` | PC | `CLIENT_ID` y `CLIENT_SECRET` de Spotify |
| `modelo.joblib`, `modelo_caras.joblib`, `modelo_personas.joblib` | PC | Modelos entrenados (voz, emociones, personas) |
| carpetas `dataset`, `caras`, `frases`, `musica` | PC | Audios, fotos, frases generadas y MP3 por emoción |
| `arranque.txt`, `error.txt`, `traza.txt` | ESP32 | Los escribe la placa para diagnosticar reinicios |

## Instalación y puesta en marcha

1. Instalar las librerías de la PC:

   ```
   pip install numpy scikit-learn joblib pyserial spotipy pygame "opencv-python<5"
   ```

   OpenCV debe ser menor que la versión 5, porque la 5 no trae los detectores de caras ni HOG.

2. Cargar el firmware MicroPython 1.29.0 (`ESP32_GENERIC_S3-SPIRAM_OCT`) en la placa con Thonny o esptool, entrando en modo descarga con el botón BOOT.
3. Abrir `main.py` en Thonny (COM3) y guardarlo en el **dispositivo MicroPython** con el nombre `main.py`. Cerrar Thonny y presionar RST.
4. Conectar el cable UART (COM5) a la PC y el cargador de 5 V al puerto COM3.
5. Comprobar el cable: `python prueba_rate.py` (debe dar cerca de 64 000 bytes por segundo).
6. Configurar Spotify: crear una app en el panel de desarrolladores de Spotify con la redirección `http://127.0.0.1:8888/callback`, guardar las claves en `spotify_claves.txt`:

   ```
   CLIENT_ID=...
   CLIENT_SECRET=...
   ```

   abrir la app de Spotify en la PC y correr `python probar_spotify.py`.
7. Entrenar la voz:

   ```
   python receptor.py
   python entrenar_local.py
   ```

   En `receptor.py` se escribe la palabra (`siguiente`, `anterior`, `pausa`, `play` y `ruido`) y se pulsa Enter para grabar 2 segundos. Los audios quedan en `dataset/<palabra>/`.
8. Entrenar las caras:

   ```
   python capturar_caras.py NOMBRE
   python entrenar_caras.py
   python entrenar_personas.py
   ```

   En `capturar_caras.py` las teclas 1 a 5 eligen la expresión y cada pulsación toma 40 fotos. El nombre no puede llevar guion bajo.
9. Correr todo:

   ```
   python principal.py
   ```

Banderas de `principal.py` (combinables): `mp3` usa música local en lugar de Spotify, `sinvoz` apaga micrófono y bocina, `sincamara` apaga la cámara. Ejemplo: `python principal.py mp3 sinvoz`.

## Uso

La ventana muestra la cámara a la izquierda y un panel a la derecha con el saludo («Hola, <Nombre>» o «No te conozco»), el ánimo, la playlist, el reproductor y el último comando de voz.

| Tecla | Acción |
| --- | --- |
| R | Registrar una persona nueva |
| Enter | Confirmar el nombre al registrarse |
| Esc | Cancelar el registro |
| Q | Salir |

**Registrar a alguien:** pulsar R, escribir el nombre (solo letras y números, de 2 a 12 caracteres), pulsar Enter y poner cada una de las cinco expresiones (cuenta atrás de 3 segundos y 24 fotos por expresión). Al terminar, el programa reentrena el reconocimiento de personas en segundos. El modelo de emociones no se actualiza hasta correr `python entrenar_caras.py`.

**Voz:** decir los comandos de uno en uno y esperar a que la bocina termine antes del siguiente.

**Música:** la playlist solo cambia con una emoción estable (5 de las últimas 8 lecturas), como máximo una vez cada 20 segundos, no cambia en pausa y neutral no la cambia.

Antes de presentar:

- [ ] `main.py` guardado en la placa y RST presionado.
- [ ] Cable de datos en COM5, cargador en COM3 y Thonny cerrado.
- [ ] Spotify abierto en la PC, o `mp3` con música en `musica/<emoción>/`.
- [ ] Las personas que pasarán están registradas y `entrenar_personas.py` ya se corrió.
- [ ] Volumen de la bocina ajustado (`VOLUMEN` en `bocina.py`) sin que la placa se apague.

## Cómo funciona

**Voz.** La grabación (`receptor.py`) guarda audios de 2 s a 16 kHz. Cada audio se recorta a 1 s alrededor de su pico, se convierte en un espectrograma log-mel (n_fft 512, salto 160, 40 bandas) y una SVM con kernel RBF calibrada (scikit-learn) lo clasifica. En vivo, `voz.py` calibra el ruido de fondo, detecta voz sobre 3 veces ese nivel (mínimo 400), clasifica los últimos 2 s y acepta el comando con confianza de 0.6 o más.

**Emociones y personas.** El detector Haar de OpenCV encuentra la cara, que se recorta a 64 × 64 en gris y se ecualiza; sobre eso se calcula un descriptor HOG de 1 764 valores. Un clasificador (SVM por defecto) decide la emoción y una regresión logística decide la persona. Si la confianza de la persona no llega al umbral, se muestra «Desconocido». El umbral se calibra solo; con tres o más personas registradas mide cuánta confianza da el modelo a quien no conoce, y con dos solo lo estima.

**Música.** `musica.py` usa spotipy: activa el modo aleatorio y empieza la playlist de la emoción en el dispositivo activo. Si «anterior» falla por no haber canción previa (403), reinicia la canción actual. Sin Spotify, usa pygame con los MP3 de `musica/<emoción>/`.

**Bocina.** `bocina.py` sintetiza la frase con la voz de Windows (System.Speech), la guarda en `frases/` y la manda a la placa al ritmo en que suena. `VOLUMEN` fija el pico máximo de todas las frases.

### Protocolo PC ↔ ESP32

Puerto UART (COM5) a 921 600 baudios. El USB nativo (COM3) es demasiado lento para audio (unos 4 KB/s) y solo sirve para programar.

| Sentido | Mensaje | Contenido |
| --- | --- | --- |
| Placa → PC | Audio del micrófono | Muestras de 32 bits, mono, 16 kHz (la PC usa los 16 bits más altos) |
| PC → placa | Sincronización | Byte `S`; la placa responde con la marca `AA 55 AA 55` |
| PC → placa | Audio para la bocina | Marca `A5 5A C3 3C`, largo en bytes (4 bytes little-endian, par, máximo 256 000) y audio de 16 bits, mono, 16 kHz |

Mientras la placa reproduce deja de mandar micrófono y la PC no escribe nada más; después la PC vuelve a sincronizar. Al abrir el puerto la PC apaga DTR y RTS para no reiniciar la placa. Desde la primera sincronización la placa activa un vigilante de 8 s: si se traba, se reinicia sola y la PC se resincroniza.

Diagnóstico en la placa: `arranque.txt` anota por qué arrancó (1 = encendido o RST, 3 = vigilante, 5 = error del programa, detallado en `error.txt`) y `traza.txt` guarda el último paso de una reproducción.

## Resultados

| Prueba | Resultado |
| --- | --- |
| Velocidad del USB nativo (COM3) | 2 695 bytes/s |
| Velocidad del UART (COM5) | 64 011 a 64 014 bytes/s |
| Reconocimiento de voz | 83 % en la primera evaluación |
| Emociones, primera versión | 54 % |
| Emociones tras regrabar triste y neutral con mejor luz | 95 % a 96 % (prueba A, dos personas) |
| Emociones con una persona que el modelo no vio (prueba B) | Baja, con solo dos personas |
| Registro de una persona nueva | Segundos |

Las cifras salen de las pruebas del equipo y dependen de la luz, el micrófono y las personas registradas. El reconocimiento de nombres funcionó en la prueba del equipo, pero no se midió con cifras.

## Problemas conocidos y soluciones

| Problema | Solución |
| --- | --- |
| Thonny o esptool no cargan el firmware (`Invalid head of packet`) | Usar el puerto correcto, modo descarga con BOOT, esptool y el firmware `SPIRAM_OCT` |
| El audio grabado es solo un pitido | Mandar el audio por el UART (COM5), no por el USB nativo |
| `AttributeError` en `cv2.HOGDescriptor` | Instalar `opencv-python<5` |
| `RuntimeError` por claves de Spotify | Crear `spotify_claves.txt` con `CLIENT_ID` y `CLIENT_SECRET` |
| La placa se apaga al hablar la bocina | Amplificador con fuente de 5 V externa y GND común, capacitores de 100 µF y volumen moderado; no usar 3V3 |
| La frase de bienvenida sale cortada | Ya corregido: memoria de recepción de 32 KB, 0.4 s de adelanto y silencio final |
| La placa se traba | Vigilante de 8 s; revisar `arranque.txt`, `error.txt` y `traza.txt` |
| Thonny falla al abrir `arranque.txt` (`TclError`) | Cerrar las pestañas o usar `print(open("arranque.txt").read())` en la consola |
| Registrar a alguien tardaba mucho | Ya corregido: solo se reentrena el modelo de personas |

## Limitaciones

- La voz, el rostro y la voz de la bocina se procesan en la PC; la placa solo captura y reproduce audio.
- Los modelos de caras dependen de la luz y de la posición frente a la cámara.
- Con solo dos personas registradas, «Desconocido» no es fiable; conviene registrar tres o cuatro.
- Spotify exige cuenta Premium y la app abierta; en modo desarrollo la app queda limitada a 5 usuarios.
- Los comandos «play» y «anterior» siguieron dando problemas con la bocina en las últimas pruebas; la causa no está confirmada.
- El micrófono también capta la música que suena en la PC.
