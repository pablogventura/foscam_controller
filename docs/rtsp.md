# RTSP Foscam (visor y reproductores)

Por que el live se corta y como mirarlo con menos cortes. Aplica al visor (`foscam view`) y a un reproductor externo (OpenDeck, ffplay, mpv).

## Resumen

| Pieza | Que importa |
|-------|-------------|
| URL | `rtsp://USER:PASS@IP:88/videoMain` o `.../videoSub` (mismo puerto que CGI, a menudo 88) |
| Transporte | TCP (`rtsp_transport=tcp`). UDP suele perderse en LAN WiFi |
| Sub stream | En varios HD es **HEVC**. Hace falta un decoder que no tire las referencias |
| Sesiones | Estas camaras bancan **pocas** sesiones RTSP a la vez |
| Visor | OpenCV/GStreamer (NVIDIA) o PyAV; no reconectar en el primer frame vacio |
| OpenDeck | mpv + `nvdec`, una ventana por camara, **con audio** |

## videoMain vs videoSub

| Stream | Uso tipico | Codec (HD recientes) |
|--------|------------|----------------------|
| `videoMain` | visor a pantalla grande | H.264 o HEVC, mas bitrate |
| `videoSub` | mosaico / OpenDeck | A menudo **HEVC** 720p, mas liviano |

`getSubVideoStreamParam` / `getVideoStreamParam`: resolucion, bitrate, fps, GOP. Un GOP largo + corte de red = mas tiempo congelado hasta el proximo IDR.

## Por que se corta (causas reales)

| Sintoma / log | Causa |
|---------------|--------|
| Visor: "Stream interrumpido, reconectando" a cada rato | Un `cap.read()` vacio **no** es fin de stream. Reconectar al primer fallo abre otra sesion RTSP sin soltar la anterior y la camara echa a todos. |
| ffplay: `Could not find ref with POC` / `Error constructing the frame RPS` | HEVC + `-fflags nobuffer` + `-framedrop` + `probesize` minusculo: el decoder pierde refs y salta. |
| ffplay: `Could not find codec parameters ... unspecified size` | `analyzeduration 0` y `probesize 32` no alcanzan para HEVC. |
| ffplay/mpv: `CSeq N expected, 0 received` | RTSP desfasado: otra sesion, TCP cortado, o la camara cerro el socket. |
| `No route to host` / timeout CGI | La camara (sobre todo WiFi) se cayo de la LAN. No es el reproductor. |
| Varias ventanas de la misma IP | Cada toque abria **otro** cliente. El firmware corta. |

El visor por defecto (GPU NVIDIA) usa **dos** RTSP: video GStreamer + sidecar PyAV de audio. Sumar ffplay/mpv a la misma camara empuja el tope de sesiones.

## Visor (`foscam view`)

Comportamiento actual:

- Reconectar solo tras varios `read()` vacios seguidos (ver `should_reconnect_after_read_failures` en `foscam/display_pacing.py`).
- Antes de reabrir, suelta el `VideoCapture` y el sidecar de audio.
- GStreamer NVIDIA: `rtspsrc protocols=tcp latency=150` (no `latency=0`).

Comparar contra un reproductor suelto (sin el visor abierto):

```bash
mpv --hwdec=nvdec --rtsp-transport=tcp \
  "rtsp://USER:PASS@192.168.1.6:88/videoSub"
```

## OpenDeck (botones de camara)

No vive en este repo. Script local (un argumento: IP):

```text
~/.config/opendeck/scripts/ffplay-cam.sh
```

Log: `~/.cache/opendeck-cam.log`.

Que hace:

- Una ventana **por IP**. Si ya hay una, la reemplaza (no apila clientes).
- Reproduce `videoSub` con **mpv** y `--hwdec=nvdec` (HEVC en GPU), con audio.
- Si mpv no esta, cae a ffplay **sin** `nobuffer` / `framedrop` / probe 32 (tambien con audio).
- Varias ventanas a la vez mezclan el sonido de cada camara.
- Si el proceso sale con error (RTSP caido), reintenta. Cerrar la ventana con la X corta el bucle.

Flags que **no** hay que volver a poner en HEVC:

```text
-fflags nobuffer
-framedrop
-probesize 32
-analyzeduration 0
-flags low_delay
--untimed / profile low-latency agresivo
```

`pkill -f 'ffplay rtsp://'` desde el comando del boton puede matar el propio `bash` del boton (la linea contiene esa cadena). El script mata por PID / patron de la IP.

## Reproductores

| Player | Cuando usarlo |
|--------|----------------|
| **mpv + nvdec** | Mejor opcion en PC con NVIDIA y `videoSub` HEVC |
| ffplay (probe normal, TCP, sin nobuffer) | Fallback; mas fragil con H.265 |
| VLC | Anda; mas pesado para un boton |
| `foscam view` | PTZ, audio con puerta, overlays |

## CGI utiles

```text
cmd=getPortInfo              # webPort / mediaPort / rtspPort
cmd=getVideoStreamParam      # main
cmd=getSubVideoStreamParam   # sub (bitrate, fps, GOP)
cmd=getSessionList           # no siempre lista clientes RTSP
```

## Fuera de este doc

Talk al parlante: [talk.md](talk.md). Alarmas FTP: [ftp-alarms.md](ftp-alarms.md).
