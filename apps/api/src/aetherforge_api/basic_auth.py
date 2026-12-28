"""Single-owner HTTP gate for the hosted demonstration."""

import base64
import binascii
import secrets

from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send


class BasicAuthGate:
    """Require one shared login before any application HTTP route is reached."""

    def __init__(self, app: ASGIApp, username: str, password: str) -> None:
        if not username or not password:
            raise ValueError("A demo username and password are required.")
        self.app = app
        self.expected = f"{username}:{password}".encode()

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "websocket":
            await send({"type": "websocket.close", "code": 1008})
            return
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        authorization = next(
            (value for key, value in scope["headers"] if key.lower() == b"authorization"),
            b"",
        )
        scheme, separator, encoded = authorization.partition(b" ")
        try:
            supplied = base64.b64decode(encoded, validate=True) if separator else b""
        except binascii.Error:
            supplied = b""
        if scheme.lower() == b"basic" and secrets.compare_digest(supplied, self.expected):
            upstream_scope = dict(scope)
            upstream_scope["headers"] = [
                (key, value) for key, value in scope["headers"] if key.lower() != b"authorization"
            ]
            await self.app(upstream_scope, receive, send)
            return
        response = PlainTextResponse(
            "Login required.",
            status_code=401,
            headers={
                "WWW-Authenticate": 'Basic realm="AetherForge"',
                "Cache-Control": "no-store",
            },
        )
        await response(scope, receive, send)
