"""Firebase Admin SDK bootstrap (Auth verification + Firestore client)."""

from __future__ import annotations

import base64
import json
import os
import threading

import firebase_admin
from firebase_admin import App as FirebaseApp
from firebase_admin import auth as fb_auth
from firebase_admin import credentials, firestore
from google.auth.credentials import AnonymousCredentials

from app.core.config import get_settings
from app.core.logging import get_logger, log_event

logger = get_logger("nuavantra.firebase")

_lock = threading.Lock()
_app: FirebaseApp | None = None


class _EmulatorCredential(credentials.Base):
    """firebase_admin-compatible credential that needs no secrets.

    The Admin SDK validates that app credentials are ``credentials.Base`` and
    resolves them eagerly (even with FIRESTORE_EMULATOR_HOST set), so we wrap
    google-auth's AnonymousCredentials in the expected type. Never used outside
    emulator mode — production paths use a service account or ADC.
    """

    def get_credential(self):  # noqa: D102 — firebase_admin interface
        return AnonymousCredentials()


def get_firebase_app() -> FirebaseApp:
    """Initialise the Admin SDK once. Emulator mode needs no credentials."""
    global _app
    if _app is not None:
        return _app
    with _lock:
        if _app is not None:
            return _app
        settings = get_settings()
        if settings.use_firebase_emulators:
            os.environ.setdefault("FIREBASE_AUTH_EMULATOR_HOST", "localhost:9099")
            os.environ.setdefault("FIRESTORE_EMULATOR_HOST", "localhost:8080")
            # Anonymous credentials: firebase-admin resolves app credentials eagerly
            # even against an emulator, and ADC does not exist locally/in CI.
            _app = firebase_admin.initialize_app(
                _EmulatorCredential(),
                options={"projectId": settings.firebase_project_id},
            )
            log_event(logger, 20, "firebase_emulator_mode", project=settings.firebase_project_id)
        elif settings.firebase_service_account_json_base64:
            raw = base64.b64decode(settings.firebase_service_account_json_base64)
            cred = credentials.Certificate(json.loads(raw))
            _app = firebase_admin.initialize_app(cred, {"projectId": settings.firebase_project_id})
        elif settings.google_application_credentials:
            cred = credentials.Certificate(settings.google_application_credentials)
            _app = firebase_admin.initialize_app(cred, {"projectId": settings.firebase_project_id})
        else:
            # Application Default Credentials (Render workload identity / gcloud ADC)
            _app = firebase_admin.initialize_app(options={"projectId": settings.firebase_project_id})
        return _app


def get_auth_admin() -> fb_auth.Client:
    get_firebase_app()
    return fb_auth


def get_firestore_client() -> firestore.client:
    get_firebase_app()
    return firestore.client()


def reset_firebase_for_tests() -> None:
    """Drop the cached app so tests can reconfigure."""
    global _app
    with _lock:
        if _app is not None:
            try:
                firebase_admin.delete_app(_app)
            except Exception:  # pragma: no cover
                pass
            _app = None
