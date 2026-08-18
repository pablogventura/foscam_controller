"""Sesion de talk Foscam por TCP 88 (FOSC cifrado)."""

from __future__ import annotations

import math
import os
import socket
import struct
import subprocess
import time
import wave
from typing import Callable, Optional

from foscam.talk_crypto import (
    TalkCryptoError,
    build_rsa_envelope,
    decrypt_fosc_body,
    encrypt_fosc_body,
    generate_rsa_session,
)
from foscam.talk_protocol import (
    CMD_AUDIO,
    CMD_CLOSE_TALK,
    CMD_KEEPALIVE,
    CMD_LOGIN,
    CMD_OPEN_TALK,
    CMD_OPEN_TALK_PREP,
    CMD_RSA_EXCHANGE,
    CMD6_INTERVAL_SEC,
    PCM_RATE_HZ,
    SERVERPUSH_HTTP,
    build_close_talk_body,
    build_keepalive_body,
    build_login_body,
    build_open_talk_body,
    chunk_pcm_cmd6,
    find_fosc_packets,
    pack_fosc,
)


class TalkError(Exception):
    """No se pudo abrir o usar el canal de talk."""


def _load_wav_if_pcm8k(path: str) -> Optional[bytes]:
    try:
        with wave.open(path, "rb") as handle:
            if (
                handle.getnchannels() == 1
                and handle.getframerate() == PCM_RATE_HZ
                and handle.getsampwidth() == 2
            ):
                return handle.readframes(handle.getnframes())
    except wave.Error:
        return None
    return None


def _load_pcm_with_av(path: str) -> bytes:
    try:
        import av
    except ImportError as exc:
        raise TalkError("Need av (PyAV) or an 8 kHz mono s16le WAV") from exc
    container = av.open(path)
    try:
        resampler = av.audio.resampler.AudioResampler(
            format="s16", layout="mono", rate=PCM_RATE_HZ,
        )
        chunks = []
        stream = container.streams.audio[0]
        for frame in container.decode(stream):
            resampled = resampler.resample(frame)
            frames = resampled if isinstance(resampled, list) else [resampled]
            for item in frames:
                if item is None:
                    continue
                chunks.append(bytes(item.planes[0]))
        flushed = resampler.resample(None)
        frames = flushed if isinstance(flushed, list) else [flushed]
        for item in frames:
            if item is None:
                continue
            chunks.append(bytes(item.planes[0]))
    finally:
        container.close()
    pcm = b"".join(chunks)
    if not pcm:
        raise TalkError("No audio samples in file")
    return pcm


def _load_pcm_with_ffmpeg(path: str) -> bytes:
    try:
        proc = subprocess.run(
            [
                "ffmpeg", "-nostdin", "-v", "error", "-i", path,
                "-f", "s16le", "-acodec", "pcm_s16le",
                "-ac", "1", "-ar", str(PCM_RATE_HZ), "pipe:1",
            ],
            check=True,
            capture_output=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise TalkError("Could not convert audio (need PyAV or ffmpeg)") from exc
    if not proc.stdout:
        raise TalkError("No audio samples in file")
    return proc.stdout


def load_pcm_8k_mono_s16le(path: str) -> bytes:
    """Carga un wav/pcm y lo deja en 8000 Hz mono s16le."""
    if not os.path.isfile(path):
        raise TalkError("Audio file not found: %s" % path)
    pcm = _load_wav_if_pcm8k(path)
    if pcm is not None:
        return pcm
    try:
        return _load_pcm_with_av(path)
    except TalkError:
        return _load_pcm_with_ffmpeg(path)


def make_beep_pcm(duration_sec: float = 1.5, freq_hz: float = 880.0, amplitude: int = 18000) -> bytes:
    """Tono seno s16le 8 kHz (util para pruebas locales)."""
    n = int(PCM_RATE_HZ * duration_sec)
    out = bytearray()
    two_pi = 2.0 * math.pi
    for i in range(n):
        sample = int(amplitude * math.sin(two_pi * freq_hz * i / PCM_RATE_HZ))
        out.extend(struct.pack("<h", max(-32767, min(32767, sample))))
    return bytes(out)


class TalkSession:
    """Handshake RSA/AES + talk por el puerto media (TCP 88 por defecto)."""

    def __init__(
        self,
        host: str,
        user: str,
        password: str,
        port: int = 88,
        timeout: float = 8.0,
    ):
        self.host = host
        self.user = user
        self.password = password
        self.port = port
        self.timeout = timeout
        self._sock: Optional[socket.socket] = None
        self._buf = b""
        self._aes_key: Optional[bytes] = None
        self._uid = int(time.time()) & 0xFFFFFFFF
        self._rsa = None

    def connect(self) -> None:
        sock = socket.create_connection((self.host, self.port), self.timeout)
        sock.settimeout(self.timeout)
        self._sock = sock
        self._buf = b""
        sock.sendall(SERVERPUSH_HTTP)
        time.sleep(0.05)
        try:
            self._rsa = generate_rsa_session()
        except TalkCryptoError as exc:
            raise TalkError("Could not generate RSA key (need cryptography or openssl)") from exc
        envelope = build_rsa_envelope(self._rsa.pub_der)
        self._send_fosc(CMD_RSA_EXCHANGE, envelope)
        body = self._recv_cmd(CMD_RSA_EXCHANGE, wait_sec=3.0)
        try:
            self._aes_key = self._rsa.extract_aes_key(body)
        except TalkCryptoError as exc:
            raise TalkError("RSA session key failed") from exc
        login = build_login_body(self.user, self.password, self._uid)
        self._send_fosc(CMD_LOGIN, encrypt_fosc_body(login, self._aes_key))
        self._send_fosc(
            CMD_KEEPALIVE,
            encrypt_fosc_body(build_keepalive_body(self._uid), self._aes_key),
        )
        self._drain(1.2)
        if not self._login_looks_ok():
            raise TalkError("Login did not return a readable device payload")

    def _login_looks_ok(self) -> bool:
        # Tras login la camara manda cmd 100/200 cifrados (presets / modelo).
        for _off, cmd, body in find_fosc_packets(self._buf):
            if cmd in (100, 200) and len(body) >= 16 and self._aes_key:
                try:
                    plain = decrypt_fosc_body(body[: len(body) // 16 * 16], self._aes_key)
                except TalkCryptoError:
                    continue
                if b"TopMost" in plain or b"MPS" in plain or b"Foscam" in plain:
                    return True
                if plain[:4] == b"\x00\x00\x00\x00" and cmd == 100:
                    return True
        return False

    def open_talk(self) -> None:
        if self._aes_key is None:
            raise TalkError("Not connected")
        body = encrypt_fosc_body(build_open_talk_body(self._uid), self._aes_key)
        self._send_fosc(CMD_OPEN_TALK_PREP, body)
        time.sleep(0.15)
        self._send_fosc(CMD_OPEN_TALK, body)
        self._drain(0.4)

    def send_pcm(self, pcm_s16le: bytes, progress: Optional[Callable[[int, int], None]] = None) -> int:
        """Envia PCM 8 kHz s16le. Devuelve el numero de frames cmd 6."""
        if self._aes_key is None or self._sock is None:
            raise TalkError("Not connected")
        frames = chunk_pcm_cmd6(pcm_s16le, self._uid)
        total = len(frames)
        for index, raw_body in enumerate(frames):
            header, pcm = raw_body[:4], raw_body[4:]
            enc_pcm = encrypt_fosc_body(pcm, self._aes_key)
            self._send_fosc(CMD_AUDIO, header + enc_pcm)
            if progress is not None:
                progress(index + 1, total)
            if index + 1 < total:
                time.sleep(CMD6_INTERVAL_SEC)
        return total

    def close_talk(self) -> None:
        if self._aes_key is None or self._sock is None:
            return
        body = encrypt_fosc_body(build_close_talk_body(self._uid), self._aes_key)
        try:
            self._send_fosc(CMD_CLOSE_TALK, body)
        except OSError:
            pass

    def close(self) -> None:
        self.close_talk()
        sock = self._sock
        self._sock = None
        if sock is not None:
            try:
                sock.close()
            except OSError:
                pass

    def _send_fosc(self, cmd: int, body: bytes) -> None:
        if self._sock is None:
            raise TalkError("Not connected")
        self._sock.sendall(pack_fosc(cmd, body))

    def _recv_cmd(self, cmd: int, wait_sec: float) -> bytes:
        deadline = time.time() + wait_sec
        while time.time() < deadline:
            self._fill_buf(max(0.05, deadline - time.time()))
            for _off, found_cmd, body in find_fosc_packets(self._buf):
                if found_cmd == cmd:
                    return body
        raise TalkError("Timeout waiting for FOSC cmd %s" % cmd)

    def _drain(self, wait_sec: float) -> None:
        self._fill_buf(wait_sec)

    def _fill_buf(self, wait_sec: float) -> None:
        if self._sock is None:
            return
        end = time.time() + wait_sec
        self._sock.settimeout(0.2)
        while time.time() < end:
            try:
                chunk = self._sock.recv(16384)
            except socket.timeout:
                continue
            except OSError:
                break
            if not chunk:
                break
            self._buf += chunk
            if len(self._buf) > 2 * 1024 * 1024:
                self._buf = self._buf[-512 * 1024:]

    def __enter__(self) -> "TalkSession":
        self.connect()
        return self

    def __exit__(self, *exc) -> None:
        self.close()


def talk_file(host: str, user: str, password: str, path: str, port: int = 88) -> int:
    """Abre talk, manda el archivo y cierra. Devuelve frames enviados."""
    pcm = load_pcm_8k_mono_s16le(path)
    session = TalkSession(host, user, password, port=port)
    try:
        session.connect()
        session.open_talk()
        sent = session.send_pcm(pcm)
        session.close_talk()
        return sent
    finally:
        session.close()
