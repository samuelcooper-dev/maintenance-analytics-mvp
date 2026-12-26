from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address


def client_address(request: Request) -> str:
    """The visitor's address. Behind Render's proxy the socket address is the proxy's."""
    forwarded = request.headers.get("cf-connecting-ip") or \
        request.headers.get("x-forwarded-for", "").split(",")[0].strip()
    return forwarded or get_remote_address(request)


limiter = Limiter(key_func=client_address)
