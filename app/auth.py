"""Google sign-in check for the deployed app.

ALLOWED_EMAILS lists who may use it. On Cloud Run an empty list locks everyone out, so a
missing setting can never leave the app open. Locally, with no list, there is no sign-in.
"""
import os

import firebase_admin
from fastapi import Header, HTTPException
from firebase_admin import auth


def allowed_emails() -> set[str]:
    return {e.strip().lower() for e in os.environ.get("ALLOWED_EMAILS", "").split(",") if e.strip()}


def required() -> bool:
    return bool(allowed_emails() or os.environ.get("K_SERVICE"))  # K_SERVICE: set by Cloud Run


def verify(token: str) -> dict:
    if not firebase_admin._apps:
        firebase_admin.initialize_app(
            options={"projectId": os.environ.get("GOOGLE_CLOUD_PROJECT")})
    return auth.verify_id_token(token)


def require_user(authorization: str = Header(default="")) -> None:
    if not required():
        return
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(401, "Sign in to continue")
    try:
        user = verify(token)
    except Exception as error:
        raise HTTPException(401, "Your sign-in has expired, sign in again") from error
    if not user.get("email_verified") or user.get("email", "").lower() not in allowed_emails():
        raise HTTPException(403, "This account is not allowed to use this app")
