# Talk Foscam (parlante)

Como mandar audio al parlante de una camara Foscam HD desde el CLI (`foscam talk --file`).

## Resumen

| Pieza | Que importa |
|-------|-------------|
| Canal | TCP al puerto media (`getPortInfo.mediaPort`, suele ser 88) |
| Arranque | HTTP `SERVERPUSH` y despues paquetes binarios `FOSC` |
| Cifrado | RSA cmd 600 (clave de sesion) + AES-128-CBC con IV cero |
| Audio | PCM s16le, 8000 Hz, mono; tramas cmd 6 de 964 bytes (60 ms) |
| CLI | `foscam talk --ip IP --user U --password P --file archivo.wav` |

El visor, el microfono y OpenDeck **no** entran aca. La sirena CGI (`setSirenConfig`) suena, pero **no** es talk.

## Criterio de exito

Se oye el archivo en el parlante. Un handshake en claro (o mal cifrado) puede devolver OK y dejar el parlante mudo.

## Lo que no funciona (y parece que si)

| Intento | Que pasa |
|---------|----------|
| CGI `setSirenConfig` | Se oye una sirena. No reproduce un wav. |
| `SERVERPUSH` + FOSC login en claro | El login puede responder OK. El parlante no reproduce. |
| TCP al `mediaPort` sin cmd 600 | Los cuerpos van en claro; el firmware nuevo (`getAudioSendMethod method=1`) los ignora para talk. |
| UDP STUN a puertos viejos de ICE | El puerto UDP es **por sesion** (ICE/P2P). Al cerrar la app, se cierra. |
| Broadcast `_IVO` / `MO_I` (UDP 20000/10000) | Descubrimiento clasico. **No** publica el puerto UDP de talk. |
| `getPortInfo.mediaPort=88` | Es el puerto media TCP/HTTP. **No** es el UDP efimero de la app. |
| `getP2PInfo` / TUTK UID | La app usa P2P/nube para ICE. En LAN no hace falta si el TCP 88 acepta RSA. |

## App oficial vs este CLI

La app (IvyIo / JNI `openTalk`) en LAN hace:

1. Senalizacion P2P/nube (p. ej. TLS a `app-access.ivyiot.io:18883`, STUN 34781, TUTK `:9999`).
2. UDP a un puerto dinamico de la camara.
3. STUN Binding (`0x0001`, magic `0x2112A442`).
4. Wrap propio `a1` (datos, header 26 bytes) y `a2` (ack 16 bytes).
5. Dentro de `a1`: `SERVERPUSH / HTTP/1.1` y FOSC (`cmd + FOSC + size + body`).

Este CLI **omite** ICE/P2P: mismo FOSC cifrado por TCP al puerto media. En firmwares MPS4060 (y similares) alcanza.

Codigo: `foscam/talk.py` (sesion TCP), `foscam/talk_protocol.py` (FOSC/STUN/wrap/PCM), `foscam/talk_crypto.py` (RSA + AES). Tests sin red: `tests/test_talk_protocol.py`.

## Flujo que usa el CLI

1. TCP al puerto media. Enviar:

```text
SERVERPUSH / HTTP/1.1
Host: 127.0.0.1:88
Accept:*/*
Connection: Keep-Alive

```

2. Generar RSA-1024 (o 512). Mandar la clave publica PKCS#1 DER en cmd **600**, sobre:

```text
u32 unk = 0
u32 len(inner)
03 00 55 aa
inner = DER de la clave publica
```

3. La camara responde cmd 600: mismo sobre, `inner` = 16 bytes ASCII (clave AES-128). El blob RSA va **sin padding** (`RSA_NO_PADDING`). PKCS1 "clasico" descifra basura de longitud variable: no usarlo.

4. Login cmd **12**: 64 bytes usuario + 64 clave + uid u32 + ceros hasta **176**, AES-CBC IV=0.

5. Keepalive cmd **15**: uid u32 + 12 ceros (16 bytes cifrados).

6. Abrir talk cmd **49** y **47** (176 bytes cifrados).

7. Audio cmd **6**: 4 bytes de cabecera (uid/seq) + 960 bytes PCM cifrados (60 ms a 8 kHz s16le). Pace 60 ms.

8. Cerrar cmd **5** (160 bytes cifrados).

Tras el login la camara suele mandar cmd 100/200 (presets, modelo) ya cifrados. Si esos cuerpos no descifran (texto tipo `TopMost` / nombre de producto), la clave AES esta mal.

## Comandos FOSC (talk)

| cmd | Direccion | Cuerpo | Notas |
|-----|-----------|--------|-------|
| 600 | ambos | sobre RSA | Intercambio de clave AES |
| 12 | cliente | 176 B AES | Login |
| 15 | cliente | 16 B AES | Keepalive |
| 13 | cliente | vacio | Noop (la app lo manda; el CLI no lo necesita) |
| 49 / 47 | cliente | 176 B AES | Abrir talk |
| 6 | cliente | 964 B | Audio; PCM de 960 B cifrado |
| 5 | cliente | 160 B AES | Cerrar talk |
| 26 / 27 | camara | cifrado | Video / audio-in (app; el CLI no los usa) |

Wrap UDP (solo si se replica el camino de la app): `foscam/talk_protocol.py` (`build_a1` / `build_a2` / STUN). El CLI de `--file` no lo usa.

## Cifrado (detalle)

- AES-128-CBC, IV 16 bytes en cero (IvySdk `CEncrypt::AES_Encode`).
- Clave de sesion: 16 caracteres imprimibles que genera la camara (`CreateRandAESKey`) y manda RSA-cifrados.
- `cryptography` no deja generar RSA-512; RSA-1024 lo acepta la camara. Fallback: `openssl genrsa`.
- No commitear pcap, APK ni dumps con claves de sesion.

## CLI

```bash
foscam talk --ip 192.168.1.6 --user USUARIO --password CLAVE --file beep.wav
```

Si el wav no es 8000 Hz mono s16le, se convierte con PyAV o `ffmpeg`. Mensajes en espanol; el CLI no imprime la contrasena ni dumps FOSC.

## CGI utiles

```text
cmd=getProductTalkFlag     # talkFlag=1
cmd=getAudioSendMethod     # method=1 = FOSC cifrado (metodo nuevo)
cmd=getPortInfo            # mediaPort TCP; no es el UDP de ICE
cmd=getP2PInfo             # uid TUTK; no hace falta para talk LAN
```

Si `talkFlag=0`, esa camara no tiene talk. Si el volumen del parlante esta en 0, no se oye aunque el protocolo este bien.

## Fuera de alcance (estado actual)

- `--mic` (hablar en vivo)
- Boton hablar en el visor
- Sirena CGI como "talk"
- Cliente P2P/TUTK para el puerto UDP de la app
