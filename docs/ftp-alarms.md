# Alarmas Foscam por FTP

Guía para que una cámara Foscam suba **capturas (snap)** y **clips (record)** a un servidor FTP al detectar movimiento / persona / sonido.

## Resumen

| Pieza | Qué importa |
|-------|-------------|
| Servidor FTP | vsftpd (u otro) en plain FTP; escritura habilitada; chroot opcional |
| Cámara | `setFtpConfig` + destino snap/record = FTP + linkage de alarma con snap/record |
| Verificación | **No** uses `testFtpServer`. Mirá archivos en el FTP o el log del demonio |
| Criterio de éxito | Aparecen `…/snap/*.jpg` y/o `…/record/*.mkv` tras una alarma real |

## Advertencia: `testFtpServer` engaña

El CGI `testFtpServer` (y el botón “Test FTP” de algunas UIs) **no es fiable** en varios firmwares (p. ej. MDS5020, MPS4060):

| Sintoma del test | Qué es en realidad |
|------------------|--------------------|
| `testResult=-1` en ~0,05 s, sin tráfico TCP al `:21` | El test falla en local / no intenta red de forma usable |
| Con `ftpAddr=ftp://IP` hay TCP, luego `AUTH TLS` y `USER` vacío → `530` | El test usa mal las credenciales; **no** es el path de alarma real |
| En el log: `CONNECT` sin `OK LOGIN` | Intentos fallidos del **test**, no de las alarmas |

Las alarmas reales sí pueden hacer `OK LOGIN` y `OK UPLOAD` con el mismo usuario/clave mientras el test sigue en `-1`.

**No uses el test CGI como criterio de aceptación.**

## Servidor FTP (recomendado: vsftpd)

Requisitos prácticos:

- Plain FTP: `ssl_enable=NO` (o TLS opcional bien probado). En vsftpd, `ssl_enable=YES` con certificados snakeoil suele dejar el demonio caído (`status=2`) y el `:21` inaccesible.
- Usuario local con permiso de escritura en el directorio raíz FTP.
- Si usás `userlist_enable=YES` y `userlist_deny=NO`, el usuario debe estar en la lista.
- PASV útil para cámaras IP:

```ini
pasv_enable=YES
pasv_min_port=40000
pasv_max_port=40100
pasv_address=<IP_LAN_DEL_SERVIDOR>
```

- `chroot_local_user=YES` + `allow_writeable_chroot=YES` es habitual; el directorio físico (p. ej. `/data/ftp`) se ve como `/` al entrar.
- Comprobación desde un PC (no desde la cámara):

```bash
curl -u USUARIO:CLAVE ftp://IP_SERVIDOR/
# o subida de prueba
echo test | curl -u USUARIO:CLAVE -T - ftp://IP_SERVIDOR/probe.txt
```

## Configurar la cámara (CGI)

Credenciales de la cámara ≠ usuario FTP (salvo que coincidan por casualidad).

### 1. Servidor FTP en la cámara

```text
cmd=setFtpConfig
ftpAddr=<IP_SERVIDOR>          # IP “pelada”, sin ftp://
ftpPort=21
mode=0                         # 0=PASV, 1=PORT
userName=<usuario_ftp>
password=<clave_ftp>
```

Comprobar con `getFtpConfig` (la clave puede venir en claro en el XML: no guardes dumps en el repo).

### 2. Destino de snap y grabación = FTP

Documentación Foscam clásica: valor `2` = FTP (sin tarjeta SD hace falta FTP para persistir clips).

En MPS4060 con firmware `2.141.2.47` eso no alcanzó: con `path=2` la cámara informó free/total 0 y `record` siguió en 0. Con `path=0` y una SD presente, `record` pasó a 1. El snap con `saveLocation=2` sí es el destino FTP de la foto. Antes de dar por buena la grabación al FTP, mirá `getDevState.record` y si aparece un archivo.

```text
cmd=setSnapConfig
snapPicQuality=1
saveLocation=2

cmd=setRecordPath
path=2
```

### 3. Duración del clip de alarma (opcional)

```text
cmd=setAlarmRecordConfig
isEnablePreRecord=1
preRecordSecs=5
alarmRecordSecs=30
```

### 4. Detección y linkage

`getMotionDetectConfig` / `setMotionDetectConfig` (y en algunos modelos `getAudioAlarmConfig`, `getCarDetectConfig`, etc.):

- `isEnable=1`
- `linkage`: bitmask de acciones. Bits habituales:
  - bit0 ring / sirena
  - bit1 mail
  - bit2 snap
  - bit3 record  

Para snap+record hace falta al menos los bits 2 y 3 (`12` = `0b1100`). Valores más altos (p. ej. `654`) pueden incluir extras del firmware (push, IA, etc.).

Si hay detección AI (persona/auto) activa pero nunca aparecen archivos, revisá si ese detector tiene su propio `linkage` (no solo el de motion “clásico”).

### Ejemplo con la consola del proyecto

```bash
foscam console --ip <IP_CAM> --user <USR_CAM> --password <PWD_CAM>

foscam> setFtpConfig ftpAddr=192.168.1.10 ftpPort=21 mode=0 userName=ftpuser password=secret
foscam> getFtpConfig
foscam> setSnapConfig snapPicQuality=1 saveLocation=2
foscam> setRecordPath path=2
foscam> getMotionDetectConfig
# No confiés en: testFtpServer ...
```

Categorías relacionadas en `foscam config` / `config_io.py`: `ftp`, `motion`, `alarm`.

## Layout típico en el servidor

Tras una alarma real, vsftpd suele dejar algo como:

```text
/data/ftp/
  FoscamCamera_<MAC_SIN_SEPARADORES>/
    snap/
      SDAlarm_YYYYMMDD-HHMMSS.jpg
    record/
      SDalarm_YYYYMMDD_HHMMSS.mkv
```

La MAC coincide con `getDevInfo` → `mac` (sin `:`). Ejemplo: MAC `E8:AB:FA:AB:F3:91` → carpeta `FoscamCamera_E8ABFAABF391`.

Un `FAIL MKDIR` en el log si la carpeta ya existe es habitual e inocuo si luego hay `OK UPLOAD`.

## Cómo verificar (criterio correcto)

1. Generá una alarma real (movimiento / persona frente a la cámara).
2. En el servidor:

```bash
ls -la /ruta/ftp/FoscamCamera_*/snap
ls -la /ruta/ftp/FoscamCamera_*/record
sudo grep -E 'LOGIN|UPLOAD|FAIL' /var/log/vsftpd.log | tail
```

3. O montá el share Samba/CIFS si lo tenés apuntando al mismo directorio.

Opcional: capturá tráfico solo si hay duda de red:

```bash
sudo tcpdump -ni <iface> host <IP_CAM> and port 21
```

Si ves `OK LOGIN` + `OK UPLOAD` y archivos nuevos, el FTP de alarmas está OK aunque `testFtpServer` diga `-1`.

## Checklist de fallo

1. ¿`getFtpConfig` tiene `ftpAddr` / `userName` correctos?
2. ¿`getSnapConfig.saveLocation` y `getRecordPath.path` incluyen FTP (`2`)?
3. ¿Hay linkage con snap y/o record? ¿La alarma que ves es motion clásico o solo AI/push?
4. ¿Desde un PC el mismo usuario FTP puede listar y escribir?
5. ¿vsftpd está `active` y `ssl_enable=NO` (si plain FTP es lo deseado)?
6. ¿`pasv_address` es la IP LAN correcta del servidor?
7. ¿Sin SD (`sdState=0`) y sin FTP usable el `record` de la cámara permanece en 0?
8. En firmware `2.141.2.47`, ¿`path=2` deja `record=0` aunque el FTP esté bien? En ese caso la grabación que sí arrancó fue con `path=0` y SD.

Si 1-6 están bien y aún no hay archivos, el problema es linkage/tipo de alarma o red saliente de esa cámara concreta, no el “Test FTP” del CGI.

## Relación con este proyecto

- Cliente CGI: `foscam/client.py` (`FoscamClient.send`)
- Consola: `foscam console` (`foscam/cgi_console.py`)
- Export/apply masivo: `foscam config` / `foscam apply` (`foscam/config_io.py`, categorías `ftp`, `motion`, `alarm`)
- El **visor** (`foscam view`) muestra estado de alarma CGI y overlays locales; **no** sustituye la subida FTP en cámara (eso lo hace el firmware hacia tu servidor).

## Qué no documentar en el repo

- Contraseñas, tokens ni dumps de `getFtpConfig` con clave en claro
- IPs o MACs de producción como si fueran valores por defecto del software
