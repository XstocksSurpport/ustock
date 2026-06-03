"""Google OAuth 登录（Starlette Session + Authlib）。"""

from __future__ import annotations

import os

from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

oauth = OAuth()
_oauth_registered = False

router = APIRouter(prefix="/api/auth", tags=["auth"])


def frontend_url() -> str:
    return os.environ.get("FRONTEND_URL", "http://127.0.0.1:5173").rstrip("/")


def auth_secret() -> str:
    return os.environ.get("AUTH_SECRET_KEY", "dev-change-this-secret-key")


def oauth_configured() -> bool:
    return bool(os.environ.get("GOOGLE_CLIENT_ID") and os.environ.get("GOOGLE_CLIENT_SECRET"))


def _callback_url() -> str:
    return f"{frontend_url()}/api/auth/google/callback"


def _register_google_oauth() -> None:
    global _oauth_registered
    if _oauth_registered:
        return
    oauth.register(
        name="google",
        client_id=os.environ.get("GOOGLE_CLIENT_ID", ""),
        client_secret=os.environ.get("GOOGLE_CLIENT_SECRET", ""),
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"},
    )
    _oauth_registered = True


@router.get("/google/login")
async def google_login(request: Request):
    if not oauth_configured():
        return JSONResponse(
            {
                "error": "google_oauth_not_configured",
                "hint": "设置 GOOGLE_CLIENT_ID / GOOGLE_CLIENT_SECRET",
            },
            status_code=503,
        )
    return await oauth.google.authorize_redirect(request, _callback_url())


@router.get("/google/callback")
async def google_callback(request: Request):
    if not oauth_configured():
        return RedirectResponse(f"{frontend_url()}/?auth_error=not_configured")
    try:
        token = await oauth.google.authorize_access_token(request)
    except Exception:
        return RedirectResponse(f"{frontend_url()}/?auth_error=denied")
    userinfo = token.get("userinfo")
    if not userinfo:
        userinfo = await oauth.google.parse_id_token(request, token)
    request.session["user"] = {
        "sub": userinfo.get("sub"),
        "email": userinfo.get("email"),
        "name": userinfo.get("name"),
        "picture": userinfo.get("picture"),
    }
    return RedirectResponse(f"{frontend_url()}/")


@router.get("/me")
async def auth_me(request: Request) -> dict:
    user = request.session.get("user")
    return {"user": user, "configured": oauth_configured()}


@router.post("/logout")
async def auth_logout(request: Request) -> dict:
    request.session.clear()
    return {"ok": True}


def setup_google_auth(app) -> None:
    _register_google_oauth()
    app.add_middleware(
        SessionMiddleware,
        secret_key=auth_secret(),
        same_site="lax",
        https_only=False,
        max_age=14 * 24 * 3600,
    )
    app.include_router(router)
