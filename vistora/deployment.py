"""Minimal opt-in access protection for a small, private research demo.

This is not a full account system. Use HTTPS at the hosting provider and a
strong random password; leave the token out of source control.
"""
import base64
import binascii
import hmac
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

DEMO_USERNAME = "vistora"


def configure_demo_access(app: FastAPI):
    required = os.getenv("VISTORA_REQUIRE_AUTH", "0") == "1"
    password = os.getenv("VISTORA_DEMO_PASSWORD", "")
    if required and len(password) < 16:
        raise RuntimeError(
            "Protected demo requires VISTORA_DEMO_PASSWORD of at least 16 characters. "
            "Set it as a private hosting environment variable."
        )
    expected = (DEMO_USERNAME + ":" + password).encode("utf-8")

    @app.middleware("http")
    async def demo_access(request: Request, call_next):
        # The hosting platform checks liveness without credentials.
        if password and request.url.path != "/health":
            header = request.headers.get("authorization", "")
            scheme, separator, encoded = header.partition(" ")
            supplied = b""
            if separator and scheme.lower() == "basic":
                try:
                    supplied = base64.b64decode(encoded, validate=True)
                except (binascii.Error, ValueError):
                    pass
            if not hmac.compare_digest(supplied, expected):
                return JSONResponse(
                    status_code=401,
                    content={"detail": "Private Vistora demo. Sign in to continue."},
                    headers={"WWW-Authenticate": 'Basic realm="Vistora research demo", charset="UTF-8"',
                             "Cache-Control": "no-store"},
                )
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        if password:
            response.headers["Cache-Control"] = "no-store"
        return response
