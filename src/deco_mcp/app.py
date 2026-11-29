"""Client for the protocol the Deco mobile app speaks on TCP 30001: TLS, then TSCP frames, then TMP packets."""

import asyncio
import base64
import hashlib
import hmac
import json
import os
import secrets
import ssl
import struct
import time
import zlib
from typing import Any

from cryptography.hazmat.primitives.ciphers.aead import AESCCM

from . import spake2p
from .web import DecoAuthError, DecoError

PORT = 30001
TSCP_HEADER = struct.Struct(">BBBBI8s4sI")
TSCP_CRC_MAGIC = 0x92BF30ED
TSCP_AUTH, TSCP_DATA = 1, 2
TMP_CHANNEL = b"TMP"
MAX_FRAME = 0x10010
TMP_HEADER = struct.Struct(">BBBBHBBII")
TMP_CRC_MAGIC = 0x5A6B7C8D
TMP_DATA, TMP_KEEPALIVE = 5, 4
KEEPALIVE = bytes([1, 1, TMP_KEEPALIVE, 0])
BUSINESS_HEADER = struct.Struct(">BBHBBHIII")
REQUEST, PULL, RESPONSE = 2, 4, 5
ALLOC = 0x0001
MAX_BODY = 65500
MAX_ITERATIONS = 1_000_000


def tscp_frame(frame_type: int, seq: int, payload: bytes, channel: bytes = b"") -> bytes:
    seq_bytes = seq.to_bytes(4, "little")
    header = TSCP_HEADER.pack(1, 1, frame_type, 0, len(payload), channel.ljust(8, b"\0"), seq_bytes, TSCP_CRC_MAGIC)
    return header[:20] + struct.pack(">I", zlib.crc32(header + payload)) + payload


def tmp_packet(seq: int, payload: bytes) -> bytes:
    header = TMP_HEADER.pack(1, 1, TMP_DATA, 0, len(payload), 0, 0, seq, TMP_CRC_MAGIC)
    return header[:12] + struct.pack(">I", zlib.crc32(header + payload)) + payload


def business_packet(opcode: int, ptype: int, txid: int, body: bytes = b"", offset: int = 0) -> bytes:
    crc = zlib.crc32(body) if body else 0
    return BUSINESS_HEADER.pack(1, 2, opcode, ptype, 0, txid, crc, len(body), offset) + body


class DecoAppClient:
    """One authenticated app-protocol session, reused across calls and serialised by a lock.

    Calls are never resent after a failure, because a write may already have been applied."""

    def __init__(self, host: str, email: str, password: str, timeout: float = 20):
        self._host, self._email, self._password, self._timeout = host, email, password, timeout
        self._lock = asyncio.Lock()
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._rejected = False

    async def close(self) -> None:
        async with self._lock:
            await self._disconnect()

    async def call(self, opcode: int, params: dict | None = None) -> Any:
        body: dict[str, Any] = {"config_version": int(time.time() * 1000)}
        if params is not None:
            body["params"] = params
        async with self._lock:
            if self._writer is None or self._reader is None or self._reader.at_eof():
                await self._connect()
            try:
                raw = await asyncio.wait_for(self._request(opcode, json.dumps(body).encode()), self._timeout)
            except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError) as error:
                await self._disconnect()
                raise DecoError(f"Deco app session failed during opcode {opcode:#06x}; not retried.") from error
        reply = json.loads(raw) if raw else {"error_code": 0, "result": None}
        if reply.get("error_code") != 0:
            raise DecoError(
                f"Deco rejected opcode {opcode:#06x}: error {reply.get('error_code')} {reply.get('msg', '')}".strip()
            )
        return reply.get("result", reply.get("data"))

    async def _connect(self) -> None:
        if self._rejected:
            raise DecoAuthError(
                "The Deco rejected these TP-Link ID credentials before; not retrying until they change."
            )
        await self._disconnect()
        tls = ssl.create_default_context()
        tls.check_hostname = False
        tls.verify_mode = ssl.CERT_NONE
        self._reader, self._writer = await asyncio.wait_for(
            asyncio.open_connection(self._host, PORT, ssl=tls), self._timeout
        )
        self._seq = secrets.randbits(32)
        self._tmp_seq = 0
        self._txid = 0
        self._cipher: AESCCM | None = None
        await self._authenticate()
        await self._request(ALLOC, b"")

    async def _disconnect(self) -> None:
        if self._writer is not None:
            self._writer.close()
            try:
                await self._writer.wait_closed()
            except OSError:
                pass
        self._reader = self._writer = None

    async def _authenticate(self) -> None:
        user_random = os.urandom(32)
        register = await self._auth_exchange(
            {
                "sub_method": "pake_register",
                "username": hashlib.sha256(self._email.encode()).hexdigest(),
                "user_random": base64.b64encode(user_random).decode(),
                "cipher_suites": [1],
                "encryption": ["aes_128_ccm"],
                "passcode_type": "userpw",
            }
        )
        if "extra_crypt" in register:
            raise DecoError("The Deco asked for an unsupported credential transform (extra_crypt).")
        iterations = int(register["iterations"])
        if not 1 <= iterations <= MAX_ITERATIONS:
            raise DecoError(f"Refusing an implausible PBKDF2 iteration count ({iterations}).")
        w0, w1 = await asyncio.to_thread(
            spake2p.derive_w0_w1, f"{self._email}/{self._password}", base64.b64decode(register["dev_salt"]), iterations
        )
        context = spake2p.tplink_context(user_random, base64.b64decode(register["dev_random"]))
        proof = spake2p.prove(
            w0, w1, secrets.randbelow(spake2p.N_ORDER - 1) + 1, base64.b64decode(register["dev_share"]), context
        )
        share = await self._auth_exchange(
            {
                "sub_method": "pake_share",
                "user_share": base64.b64encode(proof.share).decode(),
                "user_confirm": base64.b64encode(proof.confirm).decode(),
            }
        )
        if not hmac.compare_digest(base64.b64decode(share.get("dev_confirm", "")), proof.expected_verifier_confirm):
            raise DecoAuthError("The Deco's confirmation did not verify; wrong credentials or not the real Deco.")
        key = spake2p.hkdf(proof.shared_key, b"tp-kdf-info-aes128-key", 16, b"tp-kdf-salt-aes128-key")
        self._nonce_prefix = spake2p.hkdf(proof.shared_key, b"tp-kdf-info-aes128-iv", 8, b"tp-kdf-salt-aes128-iv")
        self._cipher = AESCCM(key, tag_length=16)

    async def _auth_exchange(self, params: dict) -> dict:
        await self._send(TSCP_AUTH, json.dumps({"method": "login", "params": params}).encode())
        frame_type, _, payload = await self._receive()
        reply = json.loads(payload) if frame_type == TSCP_AUTH else {}
        if reply.get("error_code") != 0:
            self._rejected = True
            await self._disconnect()
            raise DecoAuthError(
                f"The Deco refused the TP-Link ID login at {params['sub_method']} (error {reply.get('error_code')}). "
                "Check the owner's TP-Link ID email and password; it will not be retried until they change."
            )
        return reply.get("result") or {}

    async def _send(self, frame_type: int, payload: bytes) -> None:
        seq = self._seq
        self._seq = (self._seq + 1) % 2**32
        if frame_type == TSCP_DATA:
            payload = self._cipher.encrypt(self._nonce_prefix + seq.to_bytes(4, "little"), payload, None)
            frame = tscp_frame(frame_type, seq, payload, TMP_CHANNEL)
        else:
            frame = tscp_frame(frame_type, seq, payload)
        self._writer.write(frame)
        await self._writer.drain()

    async def _receive(self) -> tuple[int, bytes, bytes]:
        header = await self._reader.readexactly(TSCP_HEADER.size)
        _, _, frame_type, _, length, _, seq_bytes, crc = TSCP_HEADER.unpack(header)
        if length > MAX_FRAME:
            raise DecoError("Oversized frame from the Deco.")
        payload = await self._reader.readexactly(length)
        if zlib.crc32(header[:20] + struct.pack(">I", TSCP_CRC_MAGIC) + payload) != crc:
            raise DecoError("Corrupt frame from the Deco (CRC mismatch).")
        if frame_type == TSCP_DATA:
            payload = self._cipher.decrypt(self._nonce_prefix + seq_bytes, payload, None)
        return frame_type, seq_bytes, payload

    async def _send_business(self, packet: bytes) -> None:
        self._tmp_seq += 1
        await self._send(TSCP_DATA, tmp_packet(self._tmp_seq, packet))

    async def _request(self, opcode: int, body: bytes) -> bytes:
        if len(body) > MAX_BODY:
            raise DecoError("Request too large for the Deco app protocol.")
        txid = self._txid
        self._txid = (self._txid + 1) % 2**16
        await self._send_business(business_packet(opcode, REQUEST, txid, body))
        received = bytearray()
        while True:
            packet = await self._next_business_packet()
            _, _, op, ptype, err, tx, crc, total, offset = BUSINESS_HEADER.unpack(packet[: BUSINESS_HEADER.size])
            if (op, tx) != (opcode, txid):
                continue
            if err:
                raise DecoError(f"The Deco refused opcode {opcode:#06x} (business error {err}).")
            if ptype != RESPONSE or offset != len(received):
                raise DecoError(f"Unexpected reply framing for opcode {opcode:#06x}.")
            received += packet[BUSINESS_HEADER.size :]
            if len(received) >= total:
                if total and zlib.crc32(bytes(received)) != crc:
                    raise DecoError(f"Corrupt reply for opcode {opcode:#06x}.")
                return bytes(received)
            await self._send_business(business_packet(opcode, PULL, txid, offset=len(received)))

    async def _next_business_packet(self) -> bytes:
        while True:
            frame_type, _, unit = await self._receive()
            if frame_type != TSCP_DATA or len(unit) < 4:
                continue
            if unit[2] == TMP_KEEPALIVE:
                await self._send(TSCP_DATA, KEEPALIVE)
                continue
            if unit[2] != TMP_DATA:
                continue
            header = TMP_HEADER.unpack(unit[: TMP_HEADER.size])
            payload = unit[TMP_HEADER.size : TMP_HEADER.size + header[4]]
            expected = zlib.crc32(unit[:12] + struct.pack(">I", TMP_CRC_MAGIC) + payload)
            if expected != header[8] or len(payload) != header[4]:
                raise DecoError("Corrupt TMP packet from the Deco.")
            return payload
