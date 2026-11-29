class DecoError(Exception):
    pass


class DecoAuthError(DecoError):
    pass


def device_code(value: object) -> str:
    return str(value) if isinstance(value, int) else "unknown"
