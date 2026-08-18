"""Protocolo binario de talk Foscam: STUN, wrap a1/a2, FOSC, chunks PCM."""

from __future__ import annotations

import os
import struct
from typing import List, Optional, Tuple

FOSC_MAGIC = b"FOSC"
STUN_MAGIC_COOKIE = 0x2112A442
STUN_BINDING_REQUEST = 0x0001
STUN_BINDING_SUCCESS = 0x0101

WRAP_A1 = 0xA1
WRAP_A2 = 0xA2
A1_HEADER_SIZE = 26
A2_SIZE = 16
A1_FLAG = 0x40
A1_MAGIC = 0x53B4

CMD_LOGIN = 12
CMD_NOOP = 13
CMD_KEEPALIVE = 15
CMD_CLOSE_TALK = 5
CMD_AUDIO = 6
CMD_OPEN_TALK = 47
CMD_OPEN_TALK_PREP = 49
CMD_RSA_EXCHANGE = 600

LOGIN_BODY_SIZE = 176
OPEN_TALK_BODY_SIZE = 176
CLOSE_TALK_BODY_SIZE = 160
KEEPALIVE_BODY_SIZE = 16

PCM_RATE_HZ = 8000
PCM_CHANNELS = 1
PCM_SAMPLE_WIDTH = 2
CMD6_PCM_BYTES = 960  # 60 ms a 8 kHz s16le mono
CMD6_HEADER_BYTES = 4
CMD6_BODY_BYTES = CMD6_HEADER_BYTES + CMD6_PCM_BYTES  # 964
CMD6_INTERVAL_SEC = 0.06

SERVERPUSH_HTTP = (
    b"SERVERPUSH / HTTP/1.1\r\n"
    b"Host: 127.0.0.1:88\r\n"
    b"Accept:*/*\r\n"
    b"Connection: Keep-Alive\r\n"
    b"\r\n"
)


class TalkProtocolError(Exception):
    """Paquete FOSC/STUN/wrap mal formado."""


def pack_fosc(cmd: int, body: bytes = b"") -> bytes:
    """cmd u32 LE + FOSC + size u32 LE + body."""
    return struct.pack("<I4sI", cmd, FOSC_MAGIC, len(body)) + body


def unpack_fosc(packet: bytes) -> Tuple[int, bytes]:
    if len(packet) < 12:
        raise TalkProtocolError("FOSC packet too short")
    cmd, magic, size = struct.unpack_from("<I4sI", packet, 0)
    if magic != FOSC_MAGIC:
        raise TalkProtocolError("FOSC magic mismatch")
    body = packet[12:12 + size]
    if len(body) != size:
        raise TalkProtocolError("FOSC body truncated")
    return cmd, body


def find_fosc_packets(buf: bytes) -> List[Tuple[int, int, bytes]]:
    """Lista (offset, cmd, body) de todos los FOSC completos en buf."""
    found = []
    idx = 0
    while True:
        pos = buf.find(FOSC_MAGIC, idx)
        if pos < 4:
            break
        start = pos - 4
        if start + 12 > len(buf):
            break
        cmd, magic, size = struct.unpack_from("<I4sI", buf, start)
        if magic != FOSC_MAGIC:
            idx = pos + 4
            continue
        end = pos + 8 + size
        if end > len(buf):
            break
        found.append((start, cmd, buf[pos + 8:end]))
        idx = end
    return found


def build_stun_binding_request(txid: Optional[bytes] = None) -> bytes:
    """STUN Binding Request (RFC 5389), sin atributos."""
    if txid is None:
        txid = os.urandom(12)
    if len(txid) != 12:
        raise TalkProtocolError("STUN txid must be 12 bytes")
    return struct.pack(">HHI", STUN_BINDING_REQUEST, 0, STUN_MAGIC_COOKIE) + txid


def parse_stun_header(packet: bytes) -> Tuple[int, int, bytes]:
    """(msg_type, length, txid)."""
    if len(packet) < 20:
        raise TalkProtocolError("STUN packet too short")
    msg_type, length, cookie = struct.unpack_from(">HHI", packet, 0)
    if cookie != STUN_MAGIC_COOKIE:
        raise TalkProtocolError("STUN magic cookie mismatch")
    txid = packet[8:20]
    return msg_type, length, txid


def is_stun_binding_success(packet: bytes) -> bool:
    try:
        msg_type, _length, _txid = parse_stun_header(packet)
    except TalkProtocolError:
        return False
    return msg_type == STUN_BINDING_SUCCESS


def build_a1(seq: int, payload: bytes, inner_seq: int = 0) -> bytes:
    """Wrap UDP tipo a1 (26 bytes) + payload. Layout observado en la app."""
    header = struct.pack(
        "<IHHIIIIH",
        WRAP_A1,
        seq & 0xFFFF,
        len(payload) & 0xFFFF,
        A1_FLAG,
        inner_seq,
        A1_MAGIC,
        0x00030000,
        len(payload) & 0xFFFF,
    )
    return header + payload


def parse_a1(packet: bytes) -> Tuple[int, bytes]:
    if len(packet) < A1_HEADER_SIZE or packet[0] != WRAP_A1:
        raise TalkProtocolError("not an a1 wrap")
    seq, length = struct.unpack_from("<HH", packet, 4)
    payload = packet[A1_HEADER_SIZE:A1_HEADER_SIZE + length]
    if len(payload) != length:
        # some packets store length at the end; take remainder
        payload = packet[A1_HEADER_SIZE:]
    return seq, payload


def build_a2(ack_seq: int) -> bytes:
    """Keepalive/ack UDP tipo a2 (16 bytes)."""
    return struct.pack("<IIII", WRAP_A2, 0, A1_FLAG, ack_seq)


def parse_a2(packet: bytes) -> int:
    if len(packet) < A2_SIZE or packet[0] != WRAP_A2:
        raise TalkProtocolError("not an a2 wrap")
    _typ, _z, _flag, ack_seq = struct.unpack_from("<IIII", packet, 0)
    return ack_seq


def pad_ascii(value: bytes, size: int) -> bytes:
    return (value + b"\x00" * size)[:size]


def build_login_body(user: str, password: str, uid: int) -> bytes:
    """Login clasico 64+64+uid, relleno a 176 (multiplo AES)."""
    raw = pad_ascii(user.encode("utf-8"), 64) + pad_ascii(password.encode("utf-8"), 64)
    raw += struct.pack("<I", uid & 0xFFFFFFFF)
    if len(raw) < LOGIN_BODY_SIZE:
        raw += b"\x00" * (LOGIN_BODY_SIZE - len(raw))
    return raw[:LOGIN_BODY_SIZE]


def build_keepalive_body(uid: int) -> bytes:
    return struct.pack("<I", uid & 0xFFFFFFFF) + b"\x00" * 12


def build_open_talk_body(uid: int) -> bytes:
    return struct.pack("<I", uid & 0xFFFFFFFF) + b"\x00" * (OPEN_TALK_BODY_SIZE - 4)


def build_close_talk_body(uid: int) -> bytes:
    return struct.pack("<I", uid & 0xFFFFFFFF) + b"\x00" * (CLOSE_TALK_BODY_SIZE - 4)


def chunk_pcm_cmd6(pcm_s16le: bytes, uid: int) -> List[bytes]:
    """Parte PCM 8 kHz s16le en bodies cmd 6 de 964 bytes (uid32 + 960 PCM)."""
    frame = CMD6_PCM_BYTES
    chunks = []
    offset = 0
    seq = uid & 0xFFFFFFFF
    while offset < len(pcm_s16le):
        piece = pcm_s16le[offset:offset + frame]
        if len(piece) < frame:
            piece = piece + b"\x00" * (frame - len(piece))
        chunks.append(struct.pack("<I", seq) + piece)
        offset += frame
        seq = (seq + 1) & 0xFFFFFFFF
    return chunks


def cmd6_interval_sec() -> float:
    return CMD6_INTERVAL_SEC


def pcm_duration_sec(pcm_s16le: bytes) -> float:
    n_samples = len(pcm_s16le) // PCM_SAMPLE_WIDTH
    return n_samples / float(PCM_RATE_HZ)
