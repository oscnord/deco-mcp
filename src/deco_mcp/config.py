import os
import re
import shutil
import subprocess

KEYCHAIN_SERVICE = os.environ.get("DECO_KEYCHAIN_SERVICE", "deco-mcp")


def host() -> str:
    return os.environ.get("DECO_HOST", "https://192.168.68.1")


def allow_writes() -> bool:
    return os.environ.get("DECO_ALLOW_WRITES") == "1"


def password() -> str:
    if env := os.environ.get("DECO_PASSWORD"):
        return env
    if stored := keychain_password():
        return stored
    raise RuntimeError(
        "No Deco password found (or it is empty). Set DECO_PASSWORD, or on macOS store it in the "
        f"Keychain from a regular terminal: security add-generic-password -s {KEYCHAIN_SERVICE} -a admin -w"
    )


def keychain_password() -> str:
    if not shutil.which("security"):
        return ""
    result = subprocess.run(
        ["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-g"],
        check=False,
        capture_output=True,
        text=True,
    )
    return parse_keychain_password(result.stderr)


def parse_keychain_password(stderr: str) -> str:
    """`security -g` prints `password: "plain"`, or `password: 0x<hex>  "..."` when it is not ASCII."""
    match = re.search(r'^password: (?:0x([0-9A-F]+)|"(.*)")', stderr, re.MULTILINE)
    if not match:
        return ""
    hex_value, plain = match.groups()
    return bytes.fromhex(hex_value).decode() if hex_value else plain


TPLINK_KEYCHAIN_SERVICE = os.environ.get("DECO_TPLINK_KEYCHAIN_SERVICE", "deco-mcp-tplink")


def tplink_credentials() -> tuple[str, str]:
    email, password = os.environ.get("DECO_TPLINK_EMAIL", ""), os.environ.get("DECO_TPLINK_PASSWORD", "")
    if not (email and password) and shutil.which("security"):
        result = subprocess.run(
            ["security", "find-generic-password", "-s", TPLINK_KEYCHAIN_SERVICE, "-g"],
            check=False,
            capture_output=True,
            text=True,
        )
        account = re.search(r'"acct"<blob>="(.*)"', result.stdout)
        email, password = (account.group(1) if account else ""), parse_keychain_password(result.stderr)
    if "@" not in email or not password:
        raise RuntimeError(
            "No TP-Link ID credentials found. These features use the Deco app protocol, which logs in with the Deco "
            "owner's TP-Link ID. Set DECO_TPLINK_EMAIL and DECO_TPLINK_PASSWORD, or on macOS run in a regular terminal: "
            f"security add-generic-password -s {TPLINK_KEYCHAIN_SERVICE} -a <email> -w"
        )
    return email, password
