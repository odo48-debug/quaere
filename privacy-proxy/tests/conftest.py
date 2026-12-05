"""Fixtures compartidas.

Las variables PP_* se establecen ANTES de importar la aplicación para que
los tests corran con claves deterministas y sin depender de Redis real.
"""

from __future__ import annotations

import os

os.environ["PP_API_KEYS"] = "test-key-1,test-key-2"
os.environ["PP_ENVIRONMENT"] = "test"
os.environ["PP_LOG_LEVEL"] = "WARNING"
os.environ["PP_VAULT_TTL_SECONDS"] = "900"
os.environ["PP_LLM_BASE_URL"] = ""
os.environ["PP_LLM_API_KEY"] = ""
os.environ["PP_LLM_MODEL"] = ""

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.api.deps import (  # noqa: E402
    reset_metering_service,
    reset_vault_service,
    set_presidio_service,
)
from app.core.config import get_settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.presidio_service import PresidioService  # noqa: E402

API_KEY = "test-key-1"
AUTH_HEADERS = {"X-API-Key": API_KEY}

# Texto con PII española real y verificable (dígitos de control correctos).
SAMPLE_TEXT = (
    "Expediente del cliente Juan Pérez García.\n"
    "DNI: 12345678Z\n"
    "NIE: X1234567L\n"
    "CIF empresa: A46103834\n"
    "IBAN: ES47 2100 0413 1800 0218 0002\n"
    "CCC: 2100 0418 45 0200051332\n"
    "Email: juan.perez@example.com\n"
    "Teléfono: 612345678\n"
)


@pytest.fixture()
def settings():
    return get_settings()


@pytest.fixture()
def service(settings):
    """Servicio con motor regex determinista (no requiere Presidio/spaCy)."""
    return PresidioService(settings, engine_kind="regex")


@pytest.fixture()
def client():
    app = create_app()
    set_presidio_service(PresidioService(get_settings(), engine_kind="regex"))
    reset_vault_service()
    reset_metering_service()
    with TestClient(app) as test_client:
        yield test_client
    set_presidio_service(None)
    reset_vault_service()
    reset_metering_service()