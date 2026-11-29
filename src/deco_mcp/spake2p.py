"""SPAKE2+ prover (RFC 9383, P-256/SHA-256) with the TP-Link choices: hashed context, empty identities."""

import hashlib
import hmac
from dataclasses import dataclass

from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
A = P - 3
B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
N_ORDER = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
G = (
    0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296,
    0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5,
)

Point = tuple[int, int] | None


def point_add(p: Point, q: Point) -> Point:
    if p is None:
        return q
    if q is None:
        return p
    if p[0] == q[0] and (p[1] + q[1]) % P == 0:
        return None
    if p == q:
        slope = (3 * p[0] * p[0] + A) * pow(2 * p[1], -1, P) % P
    else:
        slope = (q[1] - p[1]) * pow(q[0] - p[0], -1, P) % P
    x = (slope * slope - p[0] - q[0]) % P
    return x, (slope * (p[0] - x) - p[1]) % P


def point_mul(k: int, p: Point) -> Point:
    result: Point = None
    for bit in bin(k % N_ORDER)[2:]:
        result = point_add(result, result)
        if bit == "1":
            result = point_add(result, p)
    return result


def point_neg(p: Point) -> Point:
    return None if p is None else (p[0], (-p[1]) % P)


def decode_point(data: bytes) -> Point:
    if len(data) == 65 and data[0] == 4:
        point = (int.from_bytes(data[1:33], "big"), int.from_bytes(data[33:], "big"))
    elif len(data) == 33 and data[0] in (2, 3):
        x = int.from_bytes(data[1:], "big")
        y = pow((x**3 + A * x + B) % P, (P + 1) // 4, P)
        point = (x, y if y % 2 == data[0] - 2 else P - y)
    else:
        raise ValueError("Unsupported point encoding")
    if (point[1] ** 2 - (point[0] ** 3 + A * point[0] + B)) % P:
        raise ValueError("Point is not on P-256")
    return point


def encode_point(p: Point) -> bytes:
    if p is None:
        raise ValueError("Cannot encode the identity point")
    return b"\x04" + p[0].to_bytes(32, "big") + p[1].to_bytes(32, "big")


M = decode_point(bytes.fromhex("02886e2f97ace46e55ba9dd7242579f2993b64e16ef3dcab95afd497333d8fa12f"))
N = decode_point(bytes.fromhex("03d8bbd6c639c62937b04d997f38c3770719c629d7014d49a24b4f98baa1292b49"))


def derive_w0_w1(credential: str, salt: bytes, iterations: int) -> tuple[int, int]:
    derived = hashlib.pbkdf2_hmac("sha256", credential.encode(), salt, iterations, 80)
    return int.from_bytes(derived[:40], "big") % N_ORDER, int.from_bytes(derived[40:], "big") % N_ORDER


def tplink_context(user_random: bytes, dev_random: bytes) -> bytes:
    return hashlib.sha256(b"PAKE V1" + user_random + dev_random).digest()


def hkdf(key: bytes, info: bytes, length: int, salt: bytes | None = None) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(key)


@dataclass(frozen=True)
class ProverResult:
    share: bytes
    confirm: bytes
    expected_verifier_confirm: bytes
    shared_key: bytes


def prove(
    w0: int, w1: int, x: int, verifier_share: bytes, context: bytes, prover_id: bytes = b"", verifier_id: bytes = b""
) -> ProverResult:
    big_x = point_add(point_mul(x, G), point_mul(w0, M))
    big_y = decode_point(verifier_share)
    unmasked = point_add(big_y, point_neg(point_mul(w0, N)))
    z, v = point_mul(x, unmasked), point_mul(w1, unmasked)
    if z is None or v is None:
        raise ValueError("Invalid verifier share")
    x_bytes, y_bytes = encode_point(big_x), encode_point(big_y)
    parts = [context, prover_id, verifier_id, encode_point(M), encode_point(N), x_bytes, y_bytes]
    parts += [encode_point(z), encode_point(v), w0.to_bytes(32, "big")]
    transcript = b"".join(len(part).to_bytes(8, "little") + part for part in parts)
    main_key = hashlib.sha256(transcript).digest()
    confirm_keys = hkdf(main_key, b"ConfirmationKeys", 64)
    return ProverResult(
        share=x_bytes,
        confirm=hmac.new(confirm_keys[:32], y_bytes, hashlib.sha256).digest(),
        expected_verifier_confirm=hmac.new(confirm_keys[32:], x_bytes, hashlib.sha256).digest(),
        shared_key=hkdf(main_key, b"SharedKey", 32),
    )
