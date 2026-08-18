# Foscam Controller

Herramientas unificadas para gestionar cámaras Foscam en la red: descubrimiento, configuración, visor en vivo y consola CGI. Compatible con la API CGI de la mayoría de modelos (FI98xx, C1, R2, etc.).

**Paquete en PyPI:** [foscam-controller](https://pypi.org/project/foscam-controller/)

---

## Instalación

### Desde PyPI (recomendado)

```bash
pip install foscam-controller
```

Para tener el comando `foscam` disponible globalmente sin afectar otros proyectos:

```bash
pipx install foscam-controller
```

### Desde el código fuente

Si clonas el repositorio:

```bash
cd foscam_controller
pip install -e .
# o con pipx:
pipx install .
```

Para actualizar o desinstalar:

```bash
pip upgrade foscam-controller
# pipx:
pipx upgrade foscam-controller
pipx uninstall foscam-controller
```

---

## Características

- **Descubrimiento**: Escaneo de la red local para encontrar cámaras Foscam (puertos 80, 88, 8080).
- **Configuración**: Exportar toda la configuración de una cámara a JSON y aplicarla a otras (con modo dry-run).
- **Visor**: GUI CustomTkinter (tema oscuro) para stream RTSP, PTZ (teclado y cruceta), snapshot, audio (PyAV o ffplay).
- **Consola CGI**: Terminal con autocompletado (Tab) para probar cualquier comando de la API.
- **Talk**: Enviar un archivo de audio al parlante (`foscam talk --file`).

---

## Requisitos

- Python 3.7+
- Red local con cámaras Foscam (misma subred)

El visor requiere **customtkinter** (se instala con el paquete). Opcional: **audio** → `av`, `sounddevice` y/o `ffplay` (FFmpeg). **Decodificación GPU** → OpenCV con GStreamer y plugins nvcodec (NVIDIA).

---

## Uso

El comando principal es **`foscam`**. Ver ayuda:

```bash
foscam --help
foscam discover --help
```

### Descubrir cámaras

```bash
foscam discover
foscam discover --network 192.168.1.0/24 --workers 100
```

### Obtener configuración

```bash
foscam config --ip 192.168.1.6 --user admin --password TU_PASSWORD [--port 88] [--save cam.json]
```

### Aplicar configuración desde JSON

```bash
# Vista previa (recomendado primero)
foscam apply --ip 192.168.1.7 --user admin --password xxx --file cam.json --dry-run
# Aplicar
foscam apply --ip 192.168.1.7 --user admin --password xxx --file cam.json
```

### Visor en vivo

```bash
foscam view --ip 192.168.1.6 --user admin --password xxx [--port 88] [--sub] [--nvidia] [--audio-gate-db -38]
```

Con GPU NVIDIA y `nvh264dec` disponible, el visor **activa decodificación NVIDIA automáticamente** (vídeo por GPU, audio por sidecar PyAV con umbral en vivo). `--no-nvidia` fuerza CPU; `--nvidia` fuerza GPU.

Interfaz: barra superior (estado, captura, silenciar), vídeo con cruceta PTZ, panel **AUDIO** / **SENSORES** a la derecha, barra inferior con **Detalles** y **Ayuda** colapsables.

| Control | Descripción |
|---------|-------------|
| Volumen | Slider 0–100 (también `a` / `z`); botón **Silenciar** |
| Umbral de ruido | Solo se oye por encima de este nivel (`--audio-gate-db` por CLI); presets Llanto / Suave / Off |
| Puerta | Indicador ABIERTA / CERRADA (pre-volumen: evalúa señal del stream) |
| Nivel audio | Medidor con línea roja = umbral |
| Movimiento (imagen) | Cambio entre frames |
| Alarma cámara | Estado vía CGI; puede mostrar N/D según modelo |

Preferencias en `~/.config/foscam-controller/viewer.json`: volumen, umbral, geometría, silenciado, `ui_scale` (default **2.0**), `hud_mode` (`full` / `minimal`), `sidebar_collapsed`.

El visor usa **HUD overlay**: el vídeo ocupa toda la ventana y los controles flotan encima con **transparencia real** (~38 % opaco en reposo; ~93 % al pasar el ratón). Por defecto se muestra el HUD completo (toolbar, panel lateral, footer). Tecla **H** alterna al **modo indicadores** (VU, puerta, movimiento, alarma, estado). Teclas **`[`** / **`]`** colapsan o expanden el panel lateral.

Escala de interfaz: `foscam view ... --ui-scale 1.5` (o `2.5`). Sin argumento usa `ui_scale` guardado o 2.0.

Atajos:

| Tecla      | Acción                    |
|-----------|----------------------------|
| Flechas   | Mover PTZ (mantener/soltar)|
| Cruceta   | PTZ con ratón (mantener/soltar)|
| 0         | Preset por defecto         |
| a / z     | Subir / bajar volumen      |
| H         | HUD completo ↔ indicadores |
| [ / ]     | Colapsar / expandir panel  |
| F11       | Pantalla completa (mantiene HUD) |
| Esc       | Salir de pantalla completa |

Ejecutar el visor como módulo (sin usar el CLI):

```bash
python -m foscam.viewer --ip 192.168.1.6 --user admin --password xxx [--sub] [--audio-gate-db -38] [--nvidia]
```

Diagnóstico de puerta de ruido (stderr): `--audio-gate-debug` o `FOSCAM_AUDIO_GATE_DEBUG=1`.

### Tests y probe de audio gate

```bash
pip install -e ".[dev]"
pytest tests/ -m "not integration"
pytest tests/ -m integration   # requiere ffmpeg en PATH

# Sin cámara: simular tono/ruido y barrer umbrales
foscam-audio-gate-probe --input-dbf -50 --gate-db -38 --volume 25 --backend pyav
foscam-audio-gate-probe --scenario noise_peak --sweep-gate="-90,-48,-38,-20"
foscam-audio-gate-probe --backend ffplay --gate-db -38   # cadena agate para ffplay
```

Diagnóstico en vivo: `foscam view ... --audio-gate-debug` (o `--no-nvidia` / `--nvidia`).

### Consola de comandos CGI

```bash
foscam console --ip 192.168.1.6 --user admin --password xxx [--port 88]
```

Dentro: `help`, `list`, `doc <comando>`, y cualquier comando CGI con parámetros `clave=valor`. **Tab** para autocompletar.

### Talk (audio al parlante)

```bash
foscam talk --ip 192.168.1.6 --user admin --password xxx --file beep.wav
```

Manda un WAV (u otro audio convertible) al parlante por el canal FOSC cifrado. Si el archivo no es PCM 8 kHz mono, se convierte. Protocolo, cifrado y lo que no alcanza (CGI sirena, TCP en claro, P2P): **[docs/talk.md](docs/talk.md)**.

### Stream RTSP (visor y OpenDeck)

El live se corta si hay demasiadas sesiones, si se reconecta al primer frame vacio, o si ffplay usa `nobuffer`/`framedrop` sobre `videoSub` HEVC. Visor, mpv+nvdec y botones OpenDeck: **[docs/rtsp.md](docs/rtsp.md)**.

### Alarmas por FTP (snap / record en servidor)

Las cámaras pueden subir JPG y clips MKV a un FTP al dispararse una alarma. Detalle, checklist del servidor (vsftpd/PASV) y comandos CGI: **[docs/ftp-alarms.md](docs/ftp-alarms.md)**.

Importante: el CGI `testFtpServer` (y muchos botones “Test FTP”) **falla con frecuencia aunque el FTP real de alarmas funcione**. El criterio de éxito es ver archivos en el servidor (`FoscamCamera_<MAC>/snap` y `…/record`) o `OK LOGIN` / `OK UPLOAD` en el log del demonio FTP, no el `testResult` del CGI.

### Sin instalar el comando global

Desde el directorio del proyecto:

```bash
python -m foscam discover
python -m foscam view --ip 192.168.1.6 --user admin --password xxx
```

---

## Estructura del proyecto

```
foscam_controller/
├── pyproject.toml          # Metadatos, dependencias y entry point
├── MANIFEST.in             # Archivos incluidos en el paquete fuente
├── requirements.txt        # Dependencias (referencia)
├── README.md
├── docs/                   # Guias internas (indice en docs/README.md)
│   ├── talk.md             # Parlante FOSC cifrado
│   ├── rtsp.md             # Live RTSP, visor, mpv/OpenDeck
│   └── ftp-alarms.md       # Alarmas por FTP (vsftpd, CGI, verificacion)
├── foscam/
│   ├── __init__.py
│   ├── __main__.py         # python -m foscam
│   ├── cli.py              # CLI (discover, config, apply, view, console, talk)
│   ├── client.py           # Cliente HTTP API CGI (FoscamClient)
│   ├── discover.py         # Descubrimiento en red
│   ├── config_io.py        # Lectura/escritura de configuración JSON
│   ├── viewer.py           # Visor (RTSP, PTZ, snapshot, audio)
│   ├── talk.py             # Sesion TCP talk --file
│   ├── talk_protocol.py    # STUN, wrap a1/a2, FOSC, chunks PCM
│   ├── talk_crypto.py      # RSA cmd 600 + AES-128-CBC
│   ├── ui/                 # Interfaz CustomTkinter del visor
│   └── cgi_console.py      # Consola interactiva CGI
└── scripts/
    └── publish_to_pypi.sh  # Publicar en PyPI (--test para Test PyPI)
```

---

## Uso como biblioteca

```python
from foscam.client import FoscamClient
from foscam.discover import FoscamDiscoverer
from foscam.config_io import FoscamConfigReader, FoscamConfigWriter

# Cliente para una cámara
client = FoscamClient("192.168.1.6", "admin", "password", port=88)
print(client.get_dev_name())
client.ptz_move("Up")
client.ptz_stop()

# Descubrir cámaras
disc = FoscamDiscoverer("192.168.1.0/24")
cameras = disc.discover(show_progress=True)

# Leer y guardar configuración
reader = FoscamConfigReader(client)
config = reader.get_all_config(show_progress=True)
reader.save_to_file("backup.json", config)

# Aplicar configuración
writer = FoscamConfigWriter(client)
writer.apply_from_file("backup.json", dry_run=False)
```

---

## Seguridad

- No subas archivos JSON de configuración que contengan contraseñas.
- Usa `--dry-run` antes de aplicar configuración en producción.

---

## Publicar en PyPI

1. Instalar: `pip install build twine`
2. Configurar token de PyPI: `TWINE_USERNAME=__token__` y `TWINE_PASSWORD=pypi-xxx` (crear en [pypi.org/manage/account/token](https://pypi.org/manage/account/token/))
3. Ejecutar:
   ```bash
   ./scripts/publish_to_pypi.sh          # PyPI
   ./scripts/publish_to_pypi.sh --test    # Test PyPI
   ```

---

## Referencias

- API CGI Foscam: documentación oficial del fabricante (Foscam IPCamera CGI User Guide).
