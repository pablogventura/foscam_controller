"""Tests unitarios del protocolo y cifrado de talk (sin red)."""

import struct

from foscam.talk_crypto import (
    aes128_cbc_decrypt,
    aes128_cbc_encrypt,
    build_rsa_envelope,
    parse_rsa_envelope,
)
from foscam.talk_protocol import (
    A1_HEADER_SIZE,
    A2_SIZE,
    CMD6_BODY_BYTES,
    CMD6_INTERVAL_SEC,
    CMD6_PCM_BYTES,
    LOGIN_BODY_SIZE,
    STUN_BINDING_REQUEST,
    STUN_BINDING_SUCCESS,
    STUN_MAGIC_COOKIE,
    build_a1,
    build_a2,
    build_keepalive_body,
    build_login_body,
    build_stun_binding_request,
    chunk_pcm_cmd6,
    is_stun_binding_success,
    pack_fosc,
    parse_a1,
    parse_a2,
    parse_stun_header,
    unpack_fosc,
)


def test_fosc_roundtrip():
    packet = pack_fosc(12, b"hello-world!!")  # 13 bytes, not used as AES
    cmd, body = unpack_fosc(packet)
    assert cmd == 12
    assert body == b"hello-world!!"


def test_stun_binding_request_and_success_fixture():
    txid = b"\x11" * 12
    req = build_stun_binding_request(txid)
    msg_type, length, got_txid = parse_stun_header(req)
    assert msg_type == STUN_BINDING_REQUEST
    assert length == 0
    assert got_txid == txid
    success = struct.pack(">HHI", STUN_BINDING_SUCCESS, 0, STUN_MAGIC_COOKIE) + txid
    assert is_stun_binding_success(success) is True
    assert is_stun_binding_success(req) is False


def test_wrap_a1_a2_roundtrip():
    payload = b"FOSC" + b"\x00" * 8
    packet = build_a1(3, payload, inner_seq=2)
    assert packet[0] == 0xA1
    assert len(packet) == A1_HEADER_SIZE + len(payload)
    seq, got = parse_a1(packet)
    assert seq == 3
    assert got == payload
    ack = build_a2(9)
    assert len(ack) == A2_SIZE
    assert parse_a2(ack) == 9


def test_login_body_size_and_fields():
    body = build_login_body("pablo", "secret", 0x11223344)
    assert len(body) == LOGIN_BODY_SIZE
    assert body.startswith(b"pablo")
    assert body[64:70] == b"secret"
    assert struct.unpack_from("<I", body, 128)[0] == 0x11223344
    ka = build_keepalive_body(7)
    assert len(ka) == 16
    assert struct.unpack_from("<I", ka)[0] == 7


def test_cmd6_chunks_960_pcm_plus_header():
    pcm = b"\x01\x00" * (CMD6_PCM_BYTES // 2)  # 480 samples, 960 bytes
    chunks = chunk_pcm_cmd6(pcm, uid=42)
    assert len(chunks) == 1
    assert len(chunks[0]) == CMD6_BODY_BYTES
    assert struct.unpack_from("<I", chunks[0])[0] == 42
    assert chunks[0][4:] == pcm
    assert CMD6_INTERVAL_SEC == 0.06


def test_cmd6_pads_short_tail_and_splits():
    pcm = b"\x02\x00" * 500  # 1000 bytes -> 2 frames
    chunks = chunk_pcm_cmd6(pcm, uid=1)
    assert len(chunks) == 2
    assert len(chunks[0]) == CMD6_BODY_BYTES
    assert len(chunks[1]) == CMD6_BODY_BYTES
    tail = pcm[CMD6_PCM_BYTES:]
    assert chunks[1][4:4 + len(tail)] == tail
    assert chunks[1][4 + len(tail):] == b"\x00" * (CMD6_PCM_BYTES - len(tail))


def test_aes128_cbc_roundtrip_zero_iv():
    key = b"Lig7OHCv63rmN065"
    plain = (b"pablo" + b"\x00" * 11) * 4  # 64 bytes
    cipher = aes128_cbc_encrypt(key, plain)
    assert cipher != plain
    assert aes128_cbc_decrypt(key, cipher) == plain


def test_aes_known_vector_ecb_via_zero_iv_one_block():
    # FIPS-197 AES-128: one block + IV 0 => same as ECB.
    key = bytes.fromhex("000102030405060708090a0b0c0d0e0f")
    plain = bytes.fromhex("00112233445566778899aabbccddeeff")
    expect = bytes.fromhex("69c4e0d86a7b0430d8cdb78070b4c55a")
    assert aes128_cbc_encrypt(key, plain) == expect


def test_rsa_envelope_parse():
    inner = b"IR28LMj3JDDsVUkT"
    body = build_rsa_envelope(inner)
    assert parse_rsa_envelope(body) == inner
    # Camera pads to RSA block size; parser still finds the key length.
    padded = body + b"\x00" * 40
    assert parse_rsa_envelope(padded) == inner
