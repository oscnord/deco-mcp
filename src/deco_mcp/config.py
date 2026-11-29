import os
import re
import subprocess
from urllib.parse import urlparse

SECURITY = "/usr/bin/security"


def host() -> str:
    return os.environ.get("DECO_HOST", "https://192.168.68.1")


def hostname() -> str:
    return urlparse(host()).hostname or host()


def allow_writes() -> bool:
    return os.environ.get("DECO_ALLOW_WRITES") == "1"


def password() -> str:
    service = os.environ.get("DECO_KEYCHAIN_SERVICE", "deco-mcp")
    secret = os.environ.get("DECO_PASSWORD") or keychain_item(service)[1]
    if not secret:
        raise RuntimeError(
            "No Deco admin password found (or it is empty). Set DECO_PASSWORD, or on macOS store it in the Keychain "
            f"from a regular terminal: security add-generic-password -s {service} -a admin -w"
        )
    return secret


def tplink_credentials() -> tuple[str, str]:
    service = os.environ.get("DECO_TPLINK_KEYCHAIN_SERVICE", "deco-mcp-tplink")
    email, secret = os.environ.get("DECO_TPLINK_EMAIL", ""), os.environ.get("DECO_TPLINK_PASSWORD", "")
    if not (email and secret):
        email, secret = keychain_item(service)
    if "@" not in email or not secret:
        raise RuntimeError(
            "No TP-Link ID credentials found. These tools use the Deco app protocol, which logs in with the Deco "
            "owner's TP-Link ID. Set DECO_TPLINK_EMAIL and DECO_TPLINK_PASSWORD, or on macOS run in a regular "
            f"terminal: security add-generic-password -s {service} -a <email> -w"
        )
    return email, secret


def keychain_item(service: str) -> tuple[str, str]:
    """(account, password) of a macOS Keychain item, or empty strings when there is none."""
    if not os.path.exists(SECURITY):
        return "", ""
    result = subprocess.run(
        [SECURITY, "find-generic-password", "-s", service, "-g"], check=False, capture_output=True, text=True
    )
    account = re.search(r'"acct"<blob>="(.*)"', result.stdout)
    return (account.group(1) if account else ""), parse_keychain_password(result.stderr)


def parse_keychain_password(stderr: str) -> str:
    """`security -g` prints `password: "plain"`, or `password: 0x<hex>  "..."` when it is not ASCII."""
    match = re.search(r'^password: (?:0x([0-9A-F]+)|"(.*)")', stderr, re.MULTILINE)
    if not match:
        return ""
    hex_value, plain = match.groups()
    return bytes.fromhex(hex_value).decode() if hex_value else plain
