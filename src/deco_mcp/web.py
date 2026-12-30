import asyncio
import base64
import hashlib
import json
import secrets
import ssl
import string
from typing import Any
from urllib.parse import urlencode

import httpx2
from cryptography.hazmat.primitives import padding as sym_padding
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .errors import DecoAuthError, DecoError, device_code

UNENCRYPTED = {"login?form=keys", "login?form=auth"}
SIGN_CHUNK = 53

WRONG_PASSWORD = -5002
LOCKED_OUT = -5003
SESSION_CONFLICT = -5001
DEFAULT_DEVICE = {"device_mac": "default"}
CERTIFICATE_CHANGED = (
    "The Deco's certificate is not the one in DECO_CERT_FILE, so nothing was sent. A factory reset or firmware update "
    "may have changed it, or something may be intercepting the connection. Tell the user; don't replace the file "
    "without their agreement."
)
TAKEN_OVER = "Something else logged in to the Deco at the same time, which ended this session. Try again in a moment."
RESTART_HINT = "Fix the stored admin password, then restart the server; logins are not retried until then."


def rsa_encrypt(text: str, modulus_hex: str, exponent_hex: str) -> str:
    key = rsa.RSAPublicNumbers(int(exponent_hex, 16), int(modulus_hex, 16)).public_key()
    width = (key.key_size + 7) // 8 * 2
    return key.encrypt(text.encode(), padding.PKCS1v15()).hex().zfill(width)


def random_digits(length: int = 16) -> str:
    return "".join(secrets.choice(string.digits) for _ in range(length))


class SessionTakenOverError(DecoError):
    pass


class Session:
    def __init__(self, password: str, sign_key: list[str], seq: int):
        self.aes_key = random_digits()
        self.aes_iv = random_digits()
        self.sign_key = sign_key
        self.seq = seq
        self.credential_hash = hashlib.md5(f"admin{password}".encode()).hexdigest()

    def _cipher(self) -> Cipher:
        return Cipher(algorithms.AES(self.aes_key.encode()), modes.CBC(self.aes_iv.encode()))

    def encrypt(self, plaintext: str) -> str:
        padder = sym_padding.PKCS7(128).padder()
        padded = padder.update(plaintext.encode()) + padder.finalize()
        encryptor = self._cipher().encryptor()
        return base64.b64encode(encryptor.update(padded) + encryptor.finalize()).decode()

    def decrypt(self, ciphertext: str) -> str:
        decryptor = self._cipher().decryptor()
        padded = decryptor.update(base64.b64decode(ciphertext)) + decryptor.finalize()
        unpadder = sym_padding.PKCS7(128).unpadder()
        return (unpadder.update(padded) + unpadder.finalize()).decode()

    def sign(self, data_length: int, include_aes_key: bool) -> str:
        message = f"h={self.credential_hash}&s={self.seq + data_length}"
        if include_aes_key:
            message = f"k={self.aes_key}&i={self.aes_iv}&{message}"
        chunks = [message[i : i + SIGN_CHUNK] for i in range(0, len(message), SIGN_CHUNK)]
        return "".join(rsa_encrypt(chunk, *self.sign_key) for chunk in chunks)

    def body(self, payload: dict, include_aes_key: bool = False) -> str:
        data = self.encrypt(json.dumps(payload))
        return urlencode({"sign": self.sign(len(data), include_aes_key), "data": data})


class DecoWebClient:
    """One admin session at a time, shared by all callers and re-established on expiry.

    The Deco allows a single admin session and encrypts replies for whoever logged in last, so an unreadable reply means
    another login took over. It locks logins after repeated failures, so after a refused login no further attempt is
    made for the life of the process."""

    def __init__(self, host: str, password: str, tls: ssl.SSLContext, timeout: float = 15):
        self._password = password
        base_url = f"{host.rstrip('/')}/cgi-bin/luci/"
        self._http = httpx2.AsyncClient(base_url=base_url, verify=tls, timeout=timeout)
        self._lock = asyncio.Lock()
        self._session: Session | None = None
        self._stok = ""
        self._rejected = False

    async def close(self) -> None:
        async with self._lock:
            await self._logout()
        await self._http.aclose()

    async def call(self, path: str, operation: str = "read", params: dict | None = None) -> Any:
        payload: dict[str, Any] = {"operation": operation}
        if params is not None:
            payload["params"] = params
        async with self._lock:
            if self._session is None:
                await self._login()
            try:
                response = await self._post(path, payload)
            except SessionTakenOverError:
                response = {"error_code": SESSION_CONFLICT}
            if response.get("error_code") in ("timeout", SESSION_CONFLICT, "permission denied"):
                await self._login()
                response = await self._post(path, payload)
        return result_of(response, path)

    async def _post(self, path: str, payload: dict, include_aes_key: bool = False) -> dict:
        url = f";stok={self._stok}/{path}"
        if path in UNENCRYPTED or self._session is None:
            reply = await self._send(url, json=payload)
            check_status(reply, path)
            return reply.json()
        body = self._session.body(payload, include_aes_key)
        reply = await self._send(url, content=body, headers={"Content-Type": "application/json"})
        if reply.status_code in (401, 403):
            return {"error_code": "timeout"}
        check_status(reply, path)
        body = reply.json()
        if isinstance(body.get("data"), str):
            try:
                return json.loads(self._session.decrypt(body["data"]))
            except ValueError as error:
                raise SessionTakenOverError(TAKEN_OVER) from error
        return body

    async def _send(self, url: str, **request: Any) -> httpx2.Response:
        try:
            return await self._http.post(url, **request)
        except httpx2.ConnectError as error:
            if "CERTIFICATE_VERIFY_FAILED" not in str(error):
                raise
            raise DecoError(CERTIFICATE_CHANGED) from error

    async def _login(self) -> None:
        if self._rejected:
            raise DecoAuthError(f"The Deco refused the admin login earlier. {RESTART_HINT}")
        self._session, self._stok = None, ""
        self._http.cookies.clear()
        password_key = result_of(await self._post("login?form=keys", {"operation": "read"}), "keys")["password"]
        auth = result_of(await self._post("login?form=auth", {"operation": "read"}), "auth")
        self._session = Session(self._password, auth["key"], int(auth["seq"]))
        payload = {"operation": "login", "params": {"password": rsa_encrypt(self._password, *password_key)}}
        response = await self._post("login?form=login", payload, include_aes_key=True)
        if response.get("error_code") == 0:
            self._stok = response["result"]["stok"]
            return
        self._session = None
        self._rejected = True
        raise login_error(response)

    async def _logout(self) -> None:
        if self._session is None:
            return
        try:
            await self._post("admin/system?form=logout", {"operation": "logout"})
        except (httpx2.HTTPError, DecoError, ValueError):
            pass
        self._session, self._stok = None, ""


def login_error(response: dict) -> DecoAuthError:
    code = response.get("error_code")
    result = response.get("result") or {}
    if code == WRONG_PASSWORD:
        return DecoAuthError(
            f"Wrong Deco admin password ({device_code(result.get('failureCount'))} of "
            f"{device_code(result.get('attemptsAllowed'))} attempts used before lockout). {RESTART_HINT}"
        )
    if code == LOCKED_OUT:
        return DecoAuthError(
            "The Deco has locked logins after too many failed attempts. Wait, then restart the server."
        )
    return DecoAuthError(f"Deco login failed with error {device_code(code)}. {RESTART_HINT}")


def check_status(reply: httpx2.Response, path: str) -> None:
    if reply.is_error:
        raise DecoError(f"The Deco answered HTTP {reply.status_code} for {path}.")


def result_of(response: dict, path: str) -> Any:
    if response.get("error_code") not in (0, None) and response.get("success") is not True:
        raise DecoError(f"Deco returned error {device_code(response.get('error_code'))} for {path}.")
    return response.get("result", response.get("data"))
