"""Cifrado FOSC de talk: RSA (intercambio) + AES-128-CBC (cuerpos)."""

from __future__ import annotations

import os
import struct
import subprocess
import tempfile
from typing import Optional

# AES-128 S-box y Rcon (FIPS-197).
_SBOX = (
    0x63, 0x7C, 0x77, 0x7B, 0xF2, 0x6B, 0x6F, 0xC5, 0x30, 0x01, 0x67, 0x2B, 0xFE, 0xD7, 0xAB, 0x76,
    0xCA, 0x82, 0xC9, 0x7D, 0xFA, 0x59, 0x47, 0xF0, 0xAD, 0xD4, 0xA2, 0xAF, 0x9C, 0xA4, 0x72, 0xC0,
    0xB7, 0xFD, 0x93, 0x26, 0x36, 0x3F, 0xF7, 0xCC, 0x34, 0xA5, 0xE5, 0xF1, 0x71, 0xD8, 0x31, 0x15,
    0x04, 0xC7, 0x23, 0xC3, 0x18, 0x96, 0x05, 0x9A, 0x07, 0x12, 0x80, 0xE2, 0xEB, 0x27, 0xB2, 0x75,
    0x09, 0x83, 0x2C, 0x1A, 0x1B, 0x6E, 0x5A, 0xA0, 0x52, 0x3B, 0xD6, 0xB3, 0x29, 0xE3, 0x2F, 0x84,
    0x53, 0xD1, 0x00, 0xED, 0x20, 0xFC, 0xB1, 0x5B, 0x6A, 0xCB, 0xBE, 0x39, 0x4A, 0x4C, 0x58, 0xCF,
    0xD0, 0xEF, 0xAA, 0xFB, 0x43, 0x4D, 0x33, 0x85, 0x45, 0xF9, 0x02, 0x7F, 0x50, 0x3C, 0x9F, 0xA8,
    0x51, 0xA3, 0x40, 0x8F, 0x92, 0x9D, 0x38, 0xF5, 0xBC, 0xB6, 0xDA, 0x21, 0x10, 0xFF, 0xF3, 0xD2,
    0xCD, 0x0C, 0x13, 0xEC, 0x5F, 0x97, 0x44, 0x17, 0xC4, 0xA7, 0x7E, 0x3D, 0x64, 0x5D, 0x19, 0x73,
    0x60, 0x81, 0x4F, 0xDC, 0x22, 0x2A, 0x90, 0x88, 0x46, 0xEE, 0xB8, 0x14, 0xDE, 0x5E, 0x0B, 0xDB,
    0xE0, 0x32, 0x3A, 0x0A, 0x49, 0x06, 0x24, 0x5C, 0xC2, 0xD3, 0xAC, 0x62, 0x91, 0x95, 0xE4, 0x79,
    0xE7, 0xC8, 0x37, 0x6D, 0x8D, 0xD5, 0x4E, 0xA9, 0x6C, 0x56, 0xF4, 0xEA, 0x65, 0x7A, 0xAE, 0x08,
    0xBA, 0x78, 0x25, 0x2E, 0x1C, 0xA6, 0xB4, 0xC6, 0xE8, 0xDD, 0x74, 0x1F, 0x4B, 0xBD, 0x8B, 0x8A,
    0x70, 0x3E, 0xB5, 0x66, 0x48, 0x03, 0xF6, 0x0E, 0x61, 0x35, 0x57, 0xB9, 0x86, 0xC1, 0x1D, 0x9E,
    0xE1, 0xF8, 0x98, 0x11, 0x69, 0xD9, 0x8E, 0x94, 0x9B, 0x1E, 0x87, 0xE9, 0xCE, 0x55, 0x28, 0xDF,
    0x8C, 0xA1, 0x89, 0x0D, 0xBF, 0xE6, 0x42, 0x68, 0x41, 0x99, 0x2D, 0x0F, 0xB0, 0x54, 0xBB, 0x16,
)
_INV_SBOX = tuple(_SBOX.index(i) for i in range(256))
_RCON = (0x00, 0x01, 0x02, 0x04, 0x08, 0x10, 0x20, 0x40, 0x80, 0x1B, 0x36)

RSA_ENVELOPE_MAGIC = b"\x03\x00\x55\xaa"
AES_KEY_LEN = 16
AES_IV_ZERO = b"\x00" * 16


class TalkCryptoError(Exception):
    """Fallo de cifrado o intercambio RSA."""


def _xtime(a: int) -> int:
    return ((a << 1) ^ 0x1B) & 0xFF if a & 0x80 else (a << 1) & 0xFF


def _mix_column(col: bytearray) -> None:
    a, b, c, d = col
    col[0] = _xtime(a) ^ _xtime(b) ^ b ^ c ^ d
    col[1] = a ^ _xtime(b) ^ _xtime(c) ^ c ^ d
    col[2] = a ^ b ^ _xtime(c) ^ _xtime(d) ^ d
    col[3] = _xtime(a) ^ a ^ b ^ c ^ _xtime(d)


def _inv_mix_column(col: bytearray) -> None:
    a, b, c, d = col

    def m9(x: int) -> int:
        return _xtime(_xtime(_xtime(x))) ^ x

    def m11(x: int) -> int:
        return _xtime(_xtime(_xtime(x))) ^ _xtime(x) ^ x

    def m13(x: int) -> int:
        return _xtime(_xtime(_xtime(x))) ^ _xtime(_xtime(x)) ^ x

    def m14(x: int) -> int:
        return _xtime(_xtime(_xtime(x))) ^ _xtime(_xtime(x)) ^ _xtime(x)

    col[0] = m14(a) ^ m11(b) ^ m13(c) ^ m9(d)
    col[1] = m9(a) ^ m14(b) ^ m11(c) ^ m13(d)
    col[2] = m13(a) ^ m9(b) ^ m14(c) ^ m11(d)
    col[3] = m11(a) ^ m13(b) ^ m9(c) ^ m14(d)


def _expand_key(key: bytes) -> list:
    if len(key) != AES_KEY_LEN:
        raise TalkCryptoError("AES key must be 16 bytes")
    w = list(key)
    for i in range(4, 44):
        t = w[(i - 1) * 4:(i - 1) * 4 + 4]
        if i % 4 == 0:
            t = [t[1], t[2], t[3], t[0]]
            t = [_SBOX[x] for x in t]
            t[0] ^= _RCON[i // 4]
        for j in range(4):
            w.append(w[(i - 4) * 4 + j] ^ t[j])
    return w


def _add_round_key(state: bytearray, rk: list, round_idx: int) -> None:
    off = round_idx * 16
    for i in range(16):
        state[i] ^= rk[off + i]


def _sub_bytes(state: bytearray, box: tuple) -> None:
    for i in range(16):
        state[i] = box[state[i]]


def _shift_rows(state: bytearray) -> None:
    s = bytes(state)
    state[0], state[4], state[8], state[12] = s[0], s[4], s[8], s[12]
    state[1], state[5], state[9], state[13] = s[5], s[9], s[13], s[1]
    state[2], state[6], state[10], state[14] = s[10], s[14], s[2], s[6]
    state[3], state[7], state[11], state[15] = s[15], s[3], s[7], s[11]


def _inv_shift_rows(state: bytearray) -> None:
    s = bytes(state)
    state[0], state[4], state[8], state[12] = s[0], s[4], s[8], s[12]
    state[1], state[5], state[9], state[13] = s[13], s[1], s[5], s[9]
    state[2], state[6], state[10], state[14] = s[10], s[14], s[2], s[6]
    state[3], state[7], state[11], state[15] = s[7], s[11], s[15], s[3]


def _aes_block(rk: list, block: bytes, decrypt: bool) -> bytes:
    state = bytearray(block)
    if not decrypt:
        _add_round_key(state, rk, 0)
        for rnd in range(1, 10):
            _sub_bytes(state, _SBOX)
            _shift_rows(state)
            for c in range(4):
                col = bytearray(state[c * 4:(c + 1) * 4])
                _mix_column(col)
                state[c * 4:(c + 1) * 4] = col
            _add_round_key(state, rk, rnd)
        _sub_bytes(state, _SBOX)
        _shift_rows(state)
        _add_round_key(state, rk, 10)
    else:
        _add_round_key(state, rk, 10)
        for rnd in range(9, 0, -1):
            _inv_shift_rows(state)
            _sub_bytes(state, _INV_SBOX)
            _add_round_key(state, rk, rnd)
            for c in range(4):
                col = bytearray(state[c * 4:(c + 1) * 4])
                _inv_mix_column(col)
                state[c * 4:(c + 1) * 4] = col
        _inv_shift_rows(state)
        _sub_bytes(state, _INV_SBOX)
        _add_round_key(state, rk, 0)
    return bytes(state)


def aes128_cbc_encrypt(key: bytes, data: bytes, iv: bytes = AES_IV_ZERO) -> bytes:
    """AES-128-CBC, IV cero por defecto (IvySdk CEncrypt). Sin padding: len % 16 == 0."""
    if len(data) % 16 != 0:
        raise TalkCryptoError("AES payload length must be a multiple of 16")
    rk = _expand_key(key)
    prev = iv
    out = bytearray()
    for i in range(0, len(data), 16):
        block = bytes(a ^ b for a, b in zip(data[i:i + 16], prev))
        enc = _aes_block(rk, block, decrypt=False)
        out.extend(enc)
        prev = enc
    return bytes(out)


def aes128_cbc_decrypt(key: bytes, data: bytes, iv: bytes = AES_IV_ZERO) -> bytes:
    if len(data) % 16 != 0:
        raise TalkCryptoError("AES payload length must be a multiple of 16")
    rk = _expand_key(key)
    prev = iv
    out = bytearray()
    for i in range(0, len(data), 16):
        chunk = data[i:i + 16]
        dec = _aes_block(rk, chunk, decrypt=True)
        out.extend(a ^ b for a, b in zip(dec, prev))
        prev = chunk
    return bytes(out)


def encrypt_fosc_body(plaintext: bytes, aes_key: bytes) -> bytes:
    """Cifra un cuerpo FOSC (multiplo de 16) con la clave de sesion."""
    return aes128_cbc_encrypt(aes_key, plaintext)


def decrypt_fosc_body(ciphertext: bytes, aes_key: bytes) -> bytes:
    return aes128_cbc_decrypt(aes_key, ciphertext)


def build_rsa_envelope(inner: bytes) -> bytes:
    """Sobre cmd 600: unk32=0, len(inner), magic 03 00 55 aa, inner."""
    return struct.pack("<II", 0, len(inner)) + RSA_ENVELOPE_MAGIC + inner


def parse_rsa_envelope(body: bytes) -> bytes:
    """Devuelve el inner (pubkey o clave AES) del sobre cmd 600."""
    if len(body) < 12:
        raise TalkCryptoError("RSA envelope too short")
    _unk, inner_len = struct.unpack_from("<II", body, 0)
    magic = body[8:12]
    if magic != RSA_ENVELOPE_MAGIC:
        raise TalkCryptoError("RSA envelope magic mismatch")
    inner = body[12:12 + inner_len]
    if len(inner) < inner_len:
        # Camara a veces rellena con ceros hasta RSA_size; tomar inner_len bytes.
        inner = body[12:]
        inner = inner[:inner_len] if len(inner) >= inner_len else inner
    if len(inner) < inner_len:
        raise TalkCryptoError("RSA envelope truncated")
    return inner[:inner_len]


class RsaSessionKey:
    """Par RSA para el intercambio cmd 600 (RSA_NO_PADDING)."""

    def __init__(self, n: int, d: int, e: int, pub_der: bytes):
        self.n = n
        self.d = d
        self.e = e
        self.pub_der = pub_der
        self.ksize = (n.bit_length() + 7) // 8

    def decrypt_nopad(self, ciphertext: bytes) -> bytes:
        if len(ciphertext) != self.ksize:
            raise TalkCryptoError(
                "RSA ciphertext size mismatch: got %d expected %d"
                % (len(ciphertext), self.ksize)
            )
        m = pow(int.from_bytes(ciphertext, "big"), self.d, self.n)
        return m.to_bytes(self.ksize, "big")

    def extract_aes_key(self, cmd600_body: bytes) -> bytes:
        """Descifra el cmd 600 de la camara y saca la clave AES-128 ASCII."""
        raw = self.decrypt_nopad(cmd600_body)
        key = parse_rsa_envelope(raw)
        if len(key) < AES_KEY_LEN:
            key = key.ljust(AES_KEY_LEN, b"\x00")
        return key[:AES_KEY_LEN]


def _rsa_from_cryptography() -> Optional[RsaSessionKey]:
    try:
        from cryptography.hazmat.primitives.asymmetric import rsa
        from cryptography.hazmat.primitives import serialization
    except ImportError:
        return None
    priv = rsa.generate_private_key(public_exponent=65537, key_size=1024)
    numbers = priv.private_numbers()
    pub_der = priv.public_key().public_bytes(
        encoding=serialization.Encoding.DER,
        format=serialization.PublicFormat.PKCS1,
    )
    return RsaSessionKey(numbers.public_numbers.n, numbers.d, 65537, pub_der)


def _parse_openssl_int(text: str, label: str) -> int:
    lines = text.splitlines()
    take = False
    parts = []
    for line in lines:
        if line.strip().startswith(label):
            take = True
            rest = line.split(":", 1)[-1].strip()
            if rest:
                parts.append(rest)
            continue
        if take:
            if line.startswith("    ") or line.startswith("\t"):
                parts.append(line.strip())
            else:
                break
    hexstr = "".join(parts).replace(":", "").replace(" ", "")
    if not hexstr:
        raise TalkCryptoError("openssl RSA field missing: %s" % label)
    return int(hexstr, 16)


def _rsa_from_openssl() -> Optional[RsaSessionKey]:
    try:
        pem = subprocess.check_output(
            ["openssl", "genrsa", "1024"], stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    with tempfile.NamedTemporaryFile(delete=False) as handle:
        handle.write(pem)
        pem_path = handle.name
    try:
        text = subprocess.check_output(
            ["openssl", "rsa", "-in", pem_path, "-text", "-noout"],
            stderr=subprocess.DEVNULL,
        ).decode("ascii", "replace")
        der = subprocess.check_output(
            ["openssl", "rsa", "-in", pem_path, "-RSAPublicKey_out", "-outform", "DER"],
            stderr=subprocess.DEVNULL,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise TalkCryptoError("openssl rsa failed") from exc
    finally:
        try:
            os.unlink(pem_path)
        except OSError:
            pass
    n = _parse_openssl_int(text, "modulus")
    d = _parse_openssl_int(text, "privateExponent")
    return RsaSessionKey(n, d, 65537, der)


def generate_rsa_session() -> RsaSessionKey:
    """RSA-1024 (la camara acepta 512 y 1024). cryptography, si no openssl."""
    key = _rsa_from_cryptography()
    if key is not None:
        return key
    key = _rsa_from_openssl()
    if key is not None:
        return key
    raise TalkCryptoError(
        "Need the cryptography package or openssl to generate an RSA key"
    )
