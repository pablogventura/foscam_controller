# AGENTS.md - foscam-controller

Guía mínima para agentes de código. Detalle de usuario en [README.md](README.md).

## Stack

- **Python** ≥3.7, empaquetado con **setuptools** (`pyproject.toml`)
- **CLI**: `argparse` -> entry point `foscam` (`foscam/cli.py`)
- **HTTP/CGI**: `requests` (`foscam/client.py`)
- **Visor**: `customtkinter` + `opencv-python` + `Pillow` + hilos (`foscam/viewer.py`)
- **Audio/stream**: `av` (PyAV), `sounddevice`; opcional `ffplay` (FFmpeg)
- **Motion/overlays**: `numpy` + OpenCV (`foscam/motion.py`)
- **GPU decode** (opcional): OpenCV+GStreamer, `nvh264dec` (NVIDIA)
- **Tests**: `pytest` (dev extra: `pip install -e ".[dev]"`)

## Comandos importantes

| Acción | Comando |
|--------|---------|
| Instalar (dev) | `pip install -e ".[dev]"` |
| Tests (CI) | `pytest tests/ -m "not integration"` |
| Tests integración | `pytest tests/ -m integration` (requiere `ffplay`/binarios) |
| Test unitario | `pytest tests/test_viewer_display.py -q` |
| CLI ayuda | `foscam --help` |
| Descubrir | `foscam discover [--network 192.168.1.0/24]` |
| Config/export | `foscam config --ip IP --user U --password P [--save cam.json]` |
| Aplicar config | `foscam apply --ip IP --user U --password P --file cam.json [--dry-run]` |
| Visor | `foscam view --ip IP --user U --password P` |
| Consola CGI | `foscam console --ip IP --user U --password P` |
| Talk (parlante) | `foscam talk --ip IP --user U --password P --file beep.wav` |
| Sin entry point | `python -m foscam <subcomando>` |
| Publicar PyPI | `./scripts/publish_to_pypi.sh` |

**No detectado**: lint, typecheck, formatter, Makefile, Docker, migrate.

## Estructura

```
foscam/
  cli.py           # subcomandos discover|config|apply|view|console|talk
  client.py        # FoscamClient (CGI HTTP)
  discover.py      # escaneo red
  config_io.py     # backup/restore JSON de cámara
  viewer.py        # visor RTSP/PTZ/audio (archivo grande)
  display_pacing.py # lógica pura de pacing/decimación (testeable)
  motion.py        # detección, overlays, auto-zoom, settings
  audio_gate.py    # puerta de ruido en vivo
  cgi_console.py   # REPL comandos CGI
  talk_protocol.py # STUN, wrap a1/a2, FOSC, chunks PCM (puro)
  talk_crypto.py   # RSA cmd 600 + AES-128-CBC
  talk.py          # sesion TCP talk --file
  ui/              # shell CustomTkinter (theme, widgets, overlay)
tests/             # pytest; marker `integration` para ffplay
scripts/           # utilidades (publish, probes)
.github/workflows/ # CI: pytest sin integration
```

Prefs del visor: `~/.config/foscam-controller/viewer.json`.

Guias: [docs/README.md](docs/README.md).

FTP / alarmas: [docs/ftp-alarms.md](docs/ftp-alarms.md). **No** usar `testFtpServer` como criterio de exito (suele fallar con el path de alarma OK).

Talk / parlante: [docs/talk.md](docs/talk.md). El TCP 88 en claro no basta; hace falta RSA cmd 600 + AES-CBC. La sirena CGI no es talk. `_IVO` / `getPortInfo.mediaPort` no dan el UDP ICE de la app; en LAN alcanza el TCP media cifrado.

RTSP / visor / OpenDeck: [docs/rtsp.md](docs/rtsp.md). No reconectar al primer `read()` vacio. `videoSub` HEVC no combina con ffplay `nobuffer`/`framedrop`. Pocas sesiones RTSP a la vez.

## Convenciones

- **Idioma**: README y mensajes CLI en español; commits recientes en inglés o español (imperativo breve).
- **Cambios mínimos**: `viewer.py` es monolítico; tocar solo lo necesario; extraer lógica pura a módulos pequeños (patrón `display_pacing.py`).
- **Settings**: dataclasses en `motion.py`; persistencia JSON en prefs del visor.
- **Errores CGI**: `FoscamClient.send()` devuelve XML texto o `None`; no asumir dict parseado.
- **UI**: tema oscuro vía `foscam/ui/theme.py`; assets en `foscam/ui/assets/`.
- **Scope**: no mezclar refactors de UI con cambios de red/CGI en el mismo diff.

## Tests

- Ubicación: `tests/test_*.py`
- CI corre solo unitarios (`not integration`)
- Integración audio: `test_audio_gate_integration.py` (necesita `ffplay`)
- Lógica de pacing: `tests/test_viewer_display.py` - preferir tests de funciones puras
- Talk: `tests/test_talk_protocol.py` (STUN, wrap, FOSC, AES; sin red)
- Cobertura mínima explícita: no detectada; añadir tests solo si cubren comportamiento real

## Qué NO hacer

- No commitear JSON con credenciales ni IPs de producción
- No ampliar scope (refactors masivos, reformatear todo, nuevas deps sin pedir)
- No tocar APIs públicas (`FoscamClient`, CLI flags) sin motivo claro
- No asumir que `foscam discover` encuentra cámaras con auth (muchas requieren credenciales)
- No hardcodear contraseñas en código ni tests
- No reescribir `viewer.py` entero para optimizar; cambios incrementales
- No duplicar el README en respuestas ni en este archivo

## Eficiencia de contexto

- Leer primero el módulo afectado, no todo `viewer.py`
- Regla Cursor opcional: `.cursor/rules/ahorro.mdc`

## Learned Patterns

- Lógica testeable del visor: funciones puras en módulo aparte (`display_pacing.py`)
- Hilos del visor: lector RTSP, prep display, Tk solo pinta
- GPU NVIDIA: auto si `nvh264dec` disponible; video OpenCV, audio sidecar PyAV (dos RTSP)
- Visor: reconectar RTSP solo tras varios `read()` vacios; soltar pipeline antes de reabrir (`display_pacing.py`)
- FTP alarmas: `testFtpServer` CGI engaña; validar con archivos/`OK UPLOAD` (ver `docs/ftp-alarms.md`)
- Talk: FOSC cifrado (RSA cmd 600 NO_PADDING + AES-128-CBC IV 0) por TCP media; chunks PCM 8 kHz / 60 ms (`docs/talk.md`)
- RTSP live: `videoSub` suele ser HEVC; mpv+nvdec mejor que ffplay low-latency; una ventana por IP (`docs/rtsp.md`)
